"""Finds Pagatica's bundled files and its portable data folder beside the app."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import APP_NAME

DATA_FOLDER_NAME = f"{APP_NAME}-data"

# Tests and the self-test point the data folder somewhere temporary with this variable.
DATA_DIR_ENV = "PAGATICA_DATA_DIR"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_dir() -> Path:
    """The folder that holds pagatica/assets, in a build or from source."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "pagatica"
    return Path(__file__).resolve().parent


def asset(*parts: str) -> Path:
    return resource_dir().joinpath("assets", *parts)


def app_location() -> Path:
    """The folder the user sees the app in: beside the .app on macOS, beside the .exe elsewhere."""
    if is_frozen():
        exe = Path(sys.executable).resolve()
        if sys.platform == "darwin" and ".app" in exe.as_posix():
            # Pagatica.app/Contents/MacOS/Pagatica -> folder holding Pagatica.app
            for parent in exe.parents:
                if parent.suffix == ".app":
                    return parent.parent
        return exe.parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override)
    return app_location() / DATA_FOLDER_NAME


def is_translocated() -> bool:
    """True when macOS runs the app from a read-only random path (App Translocation)."""
    return "/AppTranslocation/" in app_location().as_posix()


def ensure_writable(folder: Path) -> str | None:
    """Creates the folder if needed. Returns None when it can be written, else the reason."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return exc.strerror or str(exc)
    return None


def file_manager_name() -> str:
    if sys.platform == "darwin":
        return "Finder"
    if sys.platform.startswith("win"):
        return "File Explorer"
    return "the file manager"


def bin_name() -> str:
    return "Recycle Bin" if sys.platform.startswith("win") else "Trash"
