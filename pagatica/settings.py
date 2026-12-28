"""App settings in settings.json in the data folder. A broken file is kept, never overwritten."""

from __future__ import annotations

import json
import logging
import os
import shutil
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path

log = logging.getLogger(__name__)

MAX_RECENT = 8


@dataclass
class Settings:
    window_geometry: str = ""  # Base64 from QWidget.saveGeometry()
    write_splitter: str = ""  # Base64 from QSplitter.saveState(): editor and preview widths
    show_preview: bool = True
    stage: str = "write"  # Write, Design, Check or Publish, as the window was left
    preview_device: str = "ereader"
    preview_text_size: int = 100  # Percent
    appearance: str = "system"  # System, light or dark
    check_spelling: bool = True
    last_folder: str = ""
    recent_projects: list[str] = field(default_factory=list)


def _to_stored(path: str, data_dir: Path) -> str:
    """Paths are stored relative to the data folder, so moving the app with its files keeps them."""
    try:
        return Path(os.path.relpath(path, data_dir)).as_posix()
    except ValueError:
        return path


def _from_stored(value: str, data_dir: Path) -> str:
    p = Path(value)
    return str(p if p.is_absolute() else (data_dir / p).resolve())


def keep_broken(path: Path, exc: Exception) -> str:
    """Copies an unreadable file beside itself. Returns a sentence that says where the copy is."""
    stem = f"{path.stem}.broken-{date.today().isoformat()}"
    copy = path.with_name(f"{stem}.json")
    n = 2
    while copy.exists():
        copy = path.with_name(f"{stem}-{n}.json")
        n += 1
    try:
        shutil.copy2(path, copy)
        where = f"A copy of the old file is in {copy.name} in the {path.parent.name} folder."
    except OSError:
        where = "Pagatica couldn't make a copy of the old file."
    log.warning("%s unreadable (%s); kept a copy at %s; using defaults", path.name, exc, copy)
    return where


class SettingsStore:
    def __init__(self, data_dir: Path | None):
        self.data_dir = data_dir
        self.path = data_dir / "settings.json" if data_dir else None
        self.problem: str | None = None  # A message for the user about a broken file

    def load(self) -> Settings:
        settings = Settings()
        if not self.path or not self.path.exists():
            return settings
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except (OSError, ValueError) as exc:
            self._keep_broken(exc)
            return settings
        defaults = asdict(settings)
        for f in fields(Settings):
            value = data.get(f.name, defaults[f.name])
            if isinstance(value, type(defaults[f.name])):
                setattr(settings, f.name, value)
            else:
                log.warning("Setting %s had a value of the wrong type; using the default", f.name)
        settings.recent_projects = [
            _from_stored(p, self.data_dir) for p in settings.recent_projects if isinstance(p, str)
        ][:MAX_RECENT]
        if settings.last_folder:
            settings.last_folder = _from_stored(settings.last_folder, self.data_dir)
        return settings

    def _keep_broken(self, exc: Exception) -> None:
        where = keep_broken(self.path, exc)
        self.problem = f"Pagatica couldn't read its settings and started with the defaults. {where}"

    def save(self, settings: Settings) -> None:
        if not self.path:
            return
        data = asdict(settings)
        data["recent_projects"] = [_to_stored(p, self.data_dir) for p in settings.recent_projects]
        if settings.last_folder:
            data["last_folder"] = _to_stored(settings.last_folder, self.data_dir)
        tmp = self.path.with_name("settings.json.saving")
        try:
            tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            log.warning("Couldn't save settings: %s", exc)


def add_recent(settings: Settings, path: Path) -> None:
    value = str(path)
    settings.recent_projects = [value] + [p for p in settings.recent_projects if p != value]
    del settings.recent_projects[MAX_RECENT:]
