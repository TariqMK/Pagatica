"""Unpacks the bundled packs (dictionaries, EPUBCheck) the first time each one is needed.

They travel as one file each, so starting the app never pays for them."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

from .paths import asset, data_dir, ensure_writable

log = logging.getLogger(__name__)
_lock = threading.Lock()
_temp: list[tempfile.TemporaryDirectory] = []  # Kept until the app ends


def available(*parts: str) -> bool:
    return asset(*parts).is_file()


def _root() -> Path:
    folder = data_dir() / "tools"
    if ensure_writable(folder) is None:
        return folder
    if not _temp:
        _temp.append(
            tempfile.TemporaryDirectory(prefix="pagatica-tools-", ignore_cleanup_errors=True)
        )
    return Path(_temp[0].name)


class Stopped(OSError):
    """The app is closing, so unpacking stopped. Nothing half-done is left."""


def _move(tmp: Path, folder: Path) -> None:
    """Renames the finished folder. On Windows a virus scanner can hold new files for a moment."""
    for attempt in range(20):
        try:
            os.replace(tmp, folder)
            return
        except PermissionError:
            if attempt == 19 or folder.is_dir():
                raise
            time.sleep(0.25)


def _remove_older(folder: Path, stem: str) -> None:
    """Drops what an earlier version unpacked from this pack. All of it came from the app."""
    for old in folder.parent.glob(f"{stem}-*"):
        if old != folder and re.fullmatch(rf"{re.escape(stem)}-[0-9a-f]{{12}}", old.name):
            # Renamed first: Windows refuses if any of it is in use, and it stays whole.
            gone = folder.parent / f".{stem}-old-{old.name[-12:]}"
            try:
                os.replace(old, gone)
            except OSError:
                continue
            shutil.rmtree(gone, ignore_errors=True)
    # Parts left when the app was killed while unpacking. A newer one may still be in use.
    for part in folder.parent.glob(f".{stem}-*"):
        try:
            if time.time() - part.stat().st_mtime > 3600:
                shutil.rmtree(part, ignore_errors=True)
        except OSError:
            pass


def unpacked(*parts: str, keep_going: Callable[[], bool] = lambda: True) -> Path:
    """The folder with this pack's files. A changed pack gets a folder of its own.
    keep_going() False stops it and raises Stopped."""
    pack = asset(*parts)
    with _lock:
        digest = hashlib.sha256(f"{pack.stat().st_size}".encode())
        with zipfile.ZipFile(pack) as zf:
            for info in zf.infolist():
                digest.update(f"{info.filename}{info.CRC}".encode())
            folder = _root() / f"{pack.stem}-{digest.hexdigest()[:12]}"
            if folder.is_dir():
                return folder
            log.info("Unpacking %s", pack.name)
            tmp = Path(tempfile.mkdtemp(prefix=f".{pack.stem}-", dir=folder.parent))
            try:
                for info in zf.infolist():
                    if not keep_going():
                        raise Stopped("stopped")
                    out = Path(zf.extract(info, tmp))
                    mode = info.external_attr >> 16 & 0o777
                    if mode and out.is_file():
                        out.chmod(mode)
                _move(tmp, folder)
                _remove_older(folder, pack.stem)
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True)
                if folder.is_dir():  # Another Pagatica unpacked it at the same moment
                    return folder
                raise
    return folder
