"""Starts Pagatica. With --self-test it checks a build has everything it needs and exits."""

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from pagatica import APP_NAME, __version__


def _print(text: str) -> None:
    """A windowed Windows build has no console, so every print is guarded."""
    stream = sys.stdout or sys.__stdout__
    if stream is not None:
        try:
            print(text, file=stream, flush=True)
        except (OSError, ValueError):
            pass


def self_test() -> int:
    """Builds the main window without showing it and loads everything a build can miss."""
    problems: list[str] = []
    # Windows can hold Java's files for a few seconds after it ends. An error here would open a
    # message box that nobody sees, and the self-test would never end.
    with tempfile.TemporaryDirectory(
        prefix="pagatica-selftest-", ignore_cleanup_errors=True
    ) as tmp:
        tmp_path = Path(tmp)
        os.environ["PAGATICA_DATA_DIR"] = str(tmp_path / "data")
        from PySide6.QtGui import QImageReader
        from PySide6.QtWidgets import QApplication

        from pagatica import paths
        from pagatica.book import Book, Chapter, import_chapter
        from pagatica.check import check_epub
        from pagatica.epub import write_epub
        from pagatica.settings import Settings, SettingsStore

        app = QApplication.instance() or QApplication([sys.argv[0]])
        for name in ("pagatica.png", "icons/plus.svg", "icons/file-down.svg", "icons/LICENSE.txt"):
            if not paths.asset(*name.split("/")).is_file():
                problems.append(f"Missing bundled file: assets/{name}")
        formats = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
        for fmt in ("png", "jpeg", "svg"):
            if fmt not in formats:
                problems.append(f"Qt image plugin missing: {fmt}")

        window = None
        try:
            from pagatica.ui import plain_cover, theme
            from pagatica.ui.main_window import MainWindow

            if theme.icon("plus").isNull():
                problems.append("Icons can't be drawn (QtSvg)")
            window = MainWindow(SettingsStore(None), Settings())
            sample = tmp_path / "01-arrival.md"
            sample.write_text(
                "# Arrival\n\nThe boat came in at *dusk*.[^1]\n\n| a | b |\n"
                "|---|---|\n| 1 | 2 |\n\n[^1]: A note.\n",
                encoding="utf-8",
            )
            chapter = import_chapter(sample)
            if chapter.title != "Arrival":
                problems.append("Markdown import read the wrong title")
            book = Book(title="Self-test", author="Pagatica", chapters=[chapter, Chapter("Two")])
            window.load_book(book, None)
            out = tmp_path / "self-test.epub"
            write_epub(book, out, plain_cover=plain_cover.png(book))
            problems.extend(f"EPUB check: {i.message}" for i in check_epub(out))
            from pagatica.fonts import FONTS, VARIANTS

            for key, font in FONTS.items():
                for variant in VARIANTS:
                    font.file(variant)  # Raises if the file wasn't bundled
                if not theme.book_font_family(key):
                    problems.append(f"Font can't be loaded: {font.name}")
            book.font = "literata"
            write_epub(book, out, plain_cover=plain_cover.png(book))
            problems.extend(f"EPUB check with a font: {i.message}" for i in check_epub(out))
            import truststore  # noqa: F401  (the update check needs it in the build)

            from pagatica.update_check import ssl_context

            ssl_context()
            problems.extend(_pack_problems(out))
        except Exception as exc:  # Every failure is reported, none is fatal here
            problems.append(f"{type(exc).__name__}: {exc}")
        finally:
            if window is not None:
                window.setWindowModified(False)
                window.close()
                window.deleteLater()
            app.processEvents()
    for _ in range(20):
        if not os.path.isdir(tmp):
            break
        time.sleep(0.5)
        shutil.rmtree(tmp, ignore_errors=True)
    for p in problems:
        _print(p)
    if problems:
        _print(f"{APP_NAME} self-test failed")
        return 1
    _print(f"{APP_NAME} v{__version__}")
    return 0


def _pack_problems(epub: Path) -> list[str]:
    """Spell check in every language, and EPUBCheck. From source they may not be made yet."""
    from pagatica import epubcheck, paths, spelling

    problems = []
    names = {n for group in spelling.DICTIONARIES.values() for n in group}
    missing = [n for n in names if not paths.asset("spelling", f"{n}.zip").is_file()]
    if paths.is_frozen():
        problems += [f"Missing spelling dictionary: {n}" for n in sorted(missing)]
        if not epubcheck.available():
            problems.append("EPUBCheck isn't in the build")
    if "en_GB" not in missing:
        speller = spelling.Speller(("en_GB",))
        if not speller.right("harbour") or speller.right("harbuor"):
            problems.append("Spell check gives wrong answers")
    if epubcheck.available():
        version, issues = epubcheck.run(epub)
        problems.extend(f"EPUBCheck {version}: {i.message}" for i in issues)
    return problems


def epubcheck_command(epub: str) -> int:
    """pagatica --epubcheck book.epub: exit 0 clean, 2 with problems or warnings, 1 not run."""
    from pagatica import epubcheck

    if not epubcheck.available():
        _print("EPUBCheck isn't part of this copy of Pagatica.")
        return 1
    try:
        version, issues = epubcheck.run(Path(epub).resolve())
    except epubcheck.EpubCheckError as exc:
        _print(str(exc))
        return 1
    for issue in issues:
        _print(f"{issue.level}: {issue.where}: {issue.message}")
    _print(f"EPUBCheck {version}: {len(issues)} messages")
    return 2 if issues else 0


def _qt_message_handler(mode, context, message):
    from PySide6.QtCore import QtMsgType

    level = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }.get(mode, logging.WARNING)
    logging.getLogger("pagatica.qt").log(level, "%s", message)


def _plain_cover(book) -> bytes | None:
    """The cover for a book without a cover picture. Drawing it needs Qt, but no display."""
    if book.cover:
        return None
    if not sys.platform.startswith("win"):  # Offscreen Qt finds no system fonts on Windows
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    from pagatica.ui import plain_cover

    picture = plain_cover.png(book)
    del app
    return picture


def export_command(project: str, out: str) -> int:
    """Headless export for scripts: pagatica --export book.pagatica book.epub.

    Exit codes: 0 written and passed every check, 2 written with check problems, 1 not written.
    """
    from pagatica.book import ProjectError, load_project
    from pagatica.check import ERROR, check_book, check_epub
    from pagatica.epub import ExportError, write_epub

    try:
        book = load_project(Path(project))
        problems = [i for i in check_book(book) if i.level == ERROR]
        if problems:
            for issue in problems:
                _print(f"Problem: {issue.message}")
            return 1
        result = write_epub(book, Path(out), plain_cover=_plain_cover(book))
    except (ProjectError, ExportError) as exc:
        _print(str(exc))
        return 1
    issues = check_epub(result.path)
    for note in result.notes:
        _print(f"Note: {note}")
    for issue in issues:
        _print(f"EPUB check: {issue.message}")
    _print(f"Exported {result.chapters} chapters, {result.images} pictures, {result.size} bytes")
    return 2 if issues else 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--export" in sys.argv:
        i = sys.argv.index("--export")
        if len(sys.argv) < i + 3:
            _print("Usage: pagatica --export <book.pagatica> <out.epub>")
            return 1
        return export_command(sys.argv[i + 1], sys.argv[i + 2])
    if "--epubcheck" in sys.argv:
        i = sys.argv.index("--epubcheck")
        if len(sys.argv) < i + 2:
            _print("Usage: pagatica --epubcheck <book.epub>")
            return 1
        return epubcheck_command(sys.argv[i + 1])
    if "--version" in sys.argv:
        _print(f"{APP_NAME} v{__version__}")
        return 0

    started = time.monotonic()
    from PySide6.QtCore import QTimer, qInstallMessageHandler
    from PySide6.QtWidgets import QApplication

    from pagatica import app_log, paths
    from pagatica.settings import SettingsStore

    data_dir: Path | None = paths.data_dir()
    notices: list[str] = []
    problem = paths.ensure_writable(data_dir)
    if problem:
        if paths.is_translocated():
            notices.append(
                f"macOS is running {APP_NAME} from a temporary, read-only place, so settings and "
                f"the log can't be saved. Move {APP_NAME} to the Applications folder (or another "
                "folder) and open it again."
            )
        else:
            notices.append(
                f"{APP_NAME} can't write its data folder ({data_dir}): {problem}. Settings and "
                f"the log won't be saved this session. Move {APP_NAME} to a folder you can write "
                "to, such as Documents."
            )
        data_dir = None

    app_log.setup(data_dir)
    log = logging.getLogger("pagatica.startup")
    qInstallMessageHandler(_qt_message_handler)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_NAME)
    if sys.platform.startswith("linux"):
        app.setStyle("Fusion")
    screens = app.screens()
    from PySide6.QtCore import QLocale

    log.info("Language and region: %s", QLocale.system().name())
    log.info(
        "Qt %s, style %s, %d screen(s), scale %s",
        _qt_version(),
        app.style().name(),
        len(screens),
        ", ".join(f"{s.devicePixelRatio():g}" for s in screens),
    )

    from pagatica.ui import theme
    from pagatica.ui.main_window import MainWindow

    app.setWindowIcon(theme.app_icon())
    title_bar_filter = theme.TitleBarFilter(app)
    app.installEventFilter(title_bar_filter)

    store = SettingsStore(data_dir)
    settings = store.load()
    if store.problem:
        notices.append(store.problem)

    window = MainWindow(store, settings, notices)
    window.show()
    for arg in sys.argv[1:]:
        if arg.endswith(".pagatica") and Path(arg).is_file():
            window.open_project(Path(arg))
    QTimer.singleShot(0, window.offer_recovery)
    log.info("Startup took %.2f s", time.monotonic() - started)
    try:
        code = app.exec()
    finally:
        # Destroy widgets while QApplication still exists, or Qt crashes at shutdown.
        window.deleteLater()
        app.processEvents()
        del window
        app_log.end_session()
    return code


def _qt_version() -> str:
    from PySide6 import QtCore
    from PySide6 import __version__ as pyside

    return f"{QtCore.qVersion()} (PySide6 {pyside})"


if __name__ == "__main__":
    sys.exit(main())
