"""Pagatica.log: one always-on log file in the data folder that trims its oldest lines.

It never records the text of a book, and the home folder is written as ~.
"""

from __future__ import annotations

import atexit
import faulthandler
import locale
import logging
import os
import platform
import re
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from . import APP_NAME, __version__
from .paths import is_frozen

LOG_NAME = f"{APP_NAME}.log"
SEPARATOR = "=" * 72
SESSION_ENDED = "Session ended"
MAX_BYTES = 1_000_000
KEEP_BYTES = 500_000

log = logging.getLogger("pagatica")
_state: dict = {"path": None, "ended": False, "fault_file": None}


class TrimmedFileHandler(logging.FileHandler):
    """One log file that drops its oldest lines when it grows past max_bytes."""

    def __init__(self, path, max_bytes=MAX_BYTES, keep_bytes=KEEP_BYTES):
        super().__init__(path, encoding="utf-8")
        self.max_bytes, self.keep_bytes = max_bytes, keep_bytes
        self._trim()

    def emit(self, record):
        super().emit(record)
        try:
            if self.stream and os.fstat(self.stream.fileno()).st_size > self.max_bytes:
                self._trim()
        except OSError:
            pass

    def _trim(self):
        self.stream.close()
        path = Path(self.baseFilename)
        if path.exists() and path.stat().st_size > self.max_bytes:
            tail = path.read_bytes()[-self.keep_bytes :]
            tail = tail[tail.find(b"\n") + 1 :]
            path.write_bytes(b"--- older entries removed ---\n" + tail)
        self.stream = self._open()


def hide_home(text: str, home: str | None = None) -> str:
    """Replaces the home folder with ~, in both slash directions and any case on Windows."""
    home = home or str(Path.home())
    variants = {home, home.replace("\\", "/"), home.replace("/", "\\")}
    flags = re.IGNORECASE if sys.platform.startswith("win") or "\\" in home else 0
    for v in sorted(variants, key=len, reverse=True):
        text = re.sub(re.escape(v), "~", text, flags=flags)
    return text


class PrivateFormatter(logging.Formatter):
    def __init__(self):
        super().__init__("%(asctime)s %(levelname)-7s [%(area)s] %(message)s")

    def formatTime(self, record, datefmt=None):
        t = datetime.fromtimestamp(record.created).astimezone()
        offset = t.strftime("%z")
        return f"{t:%Y-%m-%d %H:%M:%S}.{int(record.msecs):03d} {offset[:3]}:{offset[3:]}"

    def format(self, record):
        name = record.name
        record.area = name.split(".")[-1] if name.startswith("pagatica.") else name
        return hide_home(super().format(record))


def build_kind(version: str = __version__) -> str:
    if re.fullmatch(r"\d+\.\d+\.\d+", version):
        kind = "release"
    elif re.fullmatch(r"\d+\.\d+\.\d+-[a-z0-9-]+\.\d+", version):
        kind = "branch build"
    else:
        kind = "development"
    return f"{kind}, {'built app' if is_frozen() else 'from source'}"


def header_lines(extra: dict[str, str] | None = None) -> list[str]:
    lines = [
        SEPARATOR,
        f"{APP_NAME} v{__version__} ({build_kind()})",
        f"OS: {platform.system()} {platform.release()} ({platform.version()}), "
        f"{platform.machine()}",
        f"Python {platform.python_version()}",
        f"Locale: {locale.getlocale()[0] or 'unknown'}",
    ]
    for key, value in (extra or {}).items():
        lines.append(f"{key}: {value}")
    return lines


def previous_session_ended(path: Path) -> bool:
    """False when the last session in the file never wrote 'Session ended'."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return True
    last = text.rfind(SEPARATOR)
    if last < 0:
        return True
    return SESSION_ENDED in text[last:]


def setup(data_dir: Path | None) -> Path | None:
    """Starts logging. Returns the log path, or None if the file can't be written."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    logging.captureWarnings(True)
    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    if data_dir is None:
        return None
    path = data_dir / LOG_NAME
    try:
        crashed = path.exists() and not previous_session_ended(path)
        handler = TrimmedFileHandler(path)
    except OSError:
        return None
    handler.setFormatter(PrivateFormatter())
    root.addHandler(handler)
    _state["path"] = path
    for line in header_lines({"Data folder": str(data_dir)}):
        log.info(line)
    if crashed:
        log.warning("The previous session did not close normally (crash or force quit)")
    try:
        _state["fault_file"] = open(path, "a", encoding="utf-8")  # noqa: SIM115
        faulthandler.enable(file=_state["fault_file"])
    except OSError:
        pass
    atexit.register(end_session)
    return path


def log_path() -> Path | None:
    return _state["path"]


def end_session() -> None:
    if _state["ended"]:
        return
    _state["ended"] = True
    log.info(SESSION_ENDED)
    for h in logging.getLogger().handlers:
        h.flush()


def flush() -> None:
    for h in logging.getLogger().handlers:
        h.flush()


def _excepthook(exc_type, exc, tb):
    logging.getLogger("pagatica.error").error("Unhandled error", exc_info=(exc_type, exc, tb))
    if sys.__stderr__ is not None and not is_frozen():
        sys.__excepthook__(exc_type, exc, tb)


def _thread_excepthook(args):
    logging.getLogger("pagatica.error").error(
        "Unhandled error in thread %s",
        args.thread.name if args.thread else "?",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )


def reveal_command(path: Path) -> list[str]:
    """The command that shows the log file in the platform's file manager."""
    if sys.platform == "darwin":
        return ["open", "-R", str(path)]
    if sys.platform.startswith("win"):
        return ["explorer", f"/select,{path}"]
    return ["xdg-open", str(path.parent)]


def reveal(path: Path) -> bool:
    """Opens the file manager without waiting. Returns False if the command can't start."""
    flush()
    try:
        subprocess.Popen(reveal_command(path), close_fds=True)  # noqa: S603
    except OSError as exc:
        log.warning("Couldn't open the file manager: %s", exc)
        return False
    return True
