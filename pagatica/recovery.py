"""Recovery copies: unsaved changes kept in the data folder, offered again after a crash.

The project file itself is never touched. Each window has one copy and holds a lock on it, so
another running Pagatica never offers a copy that is still in use.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFile, QLockFile

from .book import Book, ProjectError, from_project_dict, to_project_dict

log = logging.getLogger(__name__)
FOLDER = "recovery"


@dataclass
class Found:
    path: Path
    book: Book
    project: Path | None  # The project file the changes belong to, if it was ever saved
    saved_at: datetime
    project_changed: bool  # The project file was saved or changed after this copy was made
    lock: QLockFile


def _mtime(path: Path | None) -> float | None:
    try:
        return path.stat().st_mtime if path else None
    except OSError:
        return None


def _lock(path: Path) -> QLockFile:
    lock = QLockFile(str(path.with_suffix(".lock")))
    lock.setStaleLockTime(0)  # Only a dead owner frees it, never its age
    return lock


class Recovery:
    def __init__(self, data_dir: Path | None):
        self.folder = data_dir / FOLDER if data_dir else None
        self.path: Path | None = None
        self._held: QLockFile | None = None
        self._base: float | None = None  # The project file's time when it was opened or saved

    def opened(self, project: Path | None) -> None:
        """The book on screen now matches the project file."""
        self._base = _mtime(project)

    def write(self, book: Book, project: Path | None) -> bool:
        if not self.folder:
            return False
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if self.path is None:
                path = self.folder / f"{uuid.uuid4().hex}.json"
                lock = _lock(path)
                if not lock.tryLock(0):
                    return False
                self.path, self._held = path, lock
            data = {
                "project": str(project) if project else None,
                "project_time": self._base,
                "saved_at": datetime.now().isoformat(timespec="seconds"),
                "book": to_project_dict(book, self.path),
            }
            tmp = self.path.with_suffix(".saving")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            log.warning("Couldn't write the recovery copy: %s", exc)
            return False
        return True

    def clear(self) -> None:
        """The changes were saved, or the user chose not to keep them."""
        if self.path:
            self.path.unlink(missing_ok=True)
            self.path = None
        if self._held:
            self._held.unlock()
            self._held = None

    def find(self) -> list[Found]:
        """Copies whose window is gone, newest first. A copy that can't be read stays there."""
        found = []
        for path in self.folder.glob("*.json") if self.folder and self.folder.is_dir() else []:
            if path == self.path:
                continue
            lock = _lock(path)
            if not lock.tryLock(0):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                project = Path(data["project"]) if data.get("project") else None
                now = _mtime(project)
                found.append(
                    Found(
                        path,
                        from_project_dict(data["book"], path),
                        project,
                        datetime.fromisoformat(data["saved_at"]),
                        project is not None and now != data.get("project_time"),
                        lock,
                    )
                )
            except (OSError, ValueError, KeyError, TypeError, AttributeError, ProjectError) as exc:
                log.warning("Recovery copy %s can't be read, left in place: %s", path.name, exc)
                lock.unlock()
        return sorted(found, key=lambda f: f.saved_at, reverse=True)

    @staticmethod
    def discard(found: Found) -> None:
        """Moves a copy the user doesn't want to the bin, or leaves it if that can't be done."""
        if not QFile.moveToTrash(str(found.path)):
            log.warning("Recovery copy %s couldn't be moved to the bin", found.path.name)
            try:
                os.replace(found.path, found.path.with_suffix(".old"))
            except OSError:
                pass
        found.lock.unlock()
