"""Runs slow work (export, checks, the update check) on a background thread with progress."""

from __future__ import annotations

import copy
import logging
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from .. import epubcheck
from ..book import Book, chapter_labels
from ..check import check_book, check_epub
from ..epub import CONTENT, ExportCancelled, ExportError, chapter_file, write_epub
from ..update_check import UpdateError, check
from . import plain_cover

log = logging.getLogger(__name__)


class Worker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self._cancel = threading.Event()
        self._last_emit = 0.0

    def cancel(self) -> None:
        self._cancel.set()

    def report(self, done: int, total: int, what: str) -> bool:
        # Throttle so progress updates never slow the work down.
        now = time.monotonic()
        if now - self._last_emit > 0.05 or done == 0 or done >= total:
            self._last_emit = now
            self.progress.emit(done, total, what)
        return not self._cancel.is_set()

    def run(self) -> None:
        try:
            result = self.work()
        except ExportCancelled:
            self.cancelled.emit()
        except (ExportError, UpdateError) as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # Shown to the user and logged with its traceback
            log.exception("Background task failed")
            self.failed.emit(f"Something went wrong: {exc}")
        else:
            self.finished.emit(result)

    def work(self):
        raise NotImplementedError


class ExportWorker(Worker):
    def __init__(self, book: Book, path: Path):
        super().__init__()
        self.book = copy.deepcopy(book)
        self.plain_cover = None if book.cover else plain_cover.png(book)
        self.path = path

    def work(self):
        started = time.monotonic()
        result = write_epub(self.book, self.path, self.report, self.plain_cover)
        result.notes.extend(i.message for i in check_epub(self.path))
        log.info(
            "Exported %s: %d chapters, %d pictures, %d bytes in %.1f s (%d notes)",
            self.path,
            result.chapters,
            result.images,
            result.size,
            time.monotonic() - started,
            len(result.notes),
        )
        return result


class CheckWorker(Worker):
    """Checks the book, then builds it in a temporary folder and checks the EPUB file too,
    here and with EPUBCheck. The result: (issues, built, what EPUBCheck did)."""

    def __init__(self, book: Book):
        super().__init__()
        self.book = copy.deepcopy(book)
        self.plain_cover = None if book.cover else plain_cover.png(book)

    def work(self):
        issues = check_book(self.book)
        if not self.book.chapters:
            return issues, False, ""
        with tempfile.TemporaryDirectory(
            prefix="pagatica-check-", ignore_cleanup_errors=True
        ) as tmp:
            out = Path(tmp) / "check.epub"
            write_epub(self.book, out, self.report, self.plain_cover)
            issues.extend(check_epub(out))
            return issues, True, self._epubcheck(out, issues)

    def _epubcheck(self, out: Path, issues: list) -> str:
        """Adds what EPUBCheck finds. Returns "EPUBCheck 5.4.0", or why it didn't run."""
        if not epubcheck.available():
            return "EPUBCheck isn't part of this copy of Pagatica."
        self.progress.emit(-1, -1, "Running EPUBCheck, the official checker…")
        try:
            version, found = epubcheck.run(out, lambda: not self._cancel.is_set())
        except epubcheck.EpubCheckError as exc:
            return str(exc)
        labels = chapter_labels(self.book)
        files = {f"{CONTENT}/{chapter_file(i)}": label for i, label in enumerate(labels)}
        issues.extend(replace(i, where=files.get(i.where, i.where)) for i in found)
        return f"EPUBCheck {version}"


class UpdateWorker(Worker):
    def work(self):
        return check()


def start(worker: Worker, parent: QObject) -> QThread:
    """Runs worker.run on a new thread. The thread and worker clean themselves up."""
    thread = QThread(parent)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    for signal in (worker.finished, worker.failed, worker.cancelled):
        signal.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread.start()
    return thread
