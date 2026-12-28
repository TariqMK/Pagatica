"""Design profiles: a reading style, font and layout saved under a name, for use in any book.

They live in profiles.json in the data folder. The file is read again before every change, so two
open windows don't undo each other's profiles. A broken file is kept, never overwritten.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .book import Book
from .fonts import get_font
from .settings import keep_broken
from .styles import clean_layout, get_style

log = logging.getLogger(__name__)

MAX_NAME = 40


@dataclass(frozen=True)
class Design:
    style: str = "classic"
    font: str = ""
    layout: dict[str, str] = field(default_factory=dict)

    @classmethod
    def clean(cls, style: object, font: object, layout: object) -> Design:
        """Only what this version knows, and only the layout steps that differ from the style."""
        found = get_style(style if isinstance(style, str) else "")
        font = get_font(font if isinstance(font, str) else "")
        own = found.steps()
        steps = {k: v for k, v in clean_layout(layout).items() if own[k] != v}
        return cls(found.key, font.key if font else "", steps)

    @classmethod
    def of(cls, book: Book) -> Design:
        return cls.clean(book.style, book.font, book.layout)

    def apply(self, book: Book) -> None:
        book.style, book.font, book.layout = self.style, self.font, dict(self.layout)


def clean_name(name: str) -> str:
    return " ".join(name.split())[:MAX_NAME].strip()


class ProfileStore:
    def __init__(self, data_dir: Path | None):
        self.path = data_dir / "profiles.json" if data_dir else None  # None keeps them in memory
        self.problem: str | None = None  # A message for the user about a broken file
        self.profiles: dict[str, Design] = {}
        try:
            self._read()
        except OSError as exc:
            log.warning("Couldn't read the design profiles: %s", exc)
            self.problem = "Pagatica couldn't read your design profiles. The file is unchanged."

    def _read(self) -> None:
        """Raises OSError when the file is there but can't be opened."""
        if not self.path:
            return
        if not self.path.exists():
            self.profiles = {}
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            items = data["profiles"]
            if not isinstance(items, dict):
                raise ValueError("not an object")
        except (ValueError, KeyError, TypeError) as exc:
            where = keep_broken(self.path, exc)
            self.problem = f"Pagatica couldn't read your design profiles. {where}"
            self.profiles = {}
            return
        self.profiles = {
            name: Design.clean(d.get("style"), d.get("font"), d.get("layout"))
            for name, d in items.items()
            if isinstance(d, dict) and clean_name(name) == name and name
        }

    def names(self) -> list[str]:
        return sorted(self.profiles, key=str.casefold)

    def find(self, name: str) -> str | None:
        """The saved spelling of a name. "My novels" and "my novels" are one profile."""
        wanted = clean_name(name).casefold()
        return next((n for n in self.profiles if n.casefold() == wanted), None)

    def matching(self, design: Design) -> str | None:
        return next((n for n in self.names() if self.profiles[n] == design), None)

    def _change(self, edit: Callable[[dict[str, Design]], None]) -> None:
        """Raises OSError, and changes nothing, when the file can't be read or written."""
        before = self.profiles
        try:
            self._read()
            self.profiles = dict(self.profiles)
            edit(self.profiles)
            self._write()
        except OSError:
            self.profiles = before
            raise

    def _write(self) -> None:
        if not self.path:
            return
        items = {
            n: {"style": d.style, "font": d.font, "layout": d.layout}
            for n, d in self.profiles.items()
        }
        tmp = self.path.with_name("profiles.json.saving")
        text = json.dumps({"profiles": items}, indent=2, ensure_ascii=False)
        tmp.write_text(text + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def save(self, name: str, design: Design) -> None:
        def edit(profiles):
            profiles.pop(self.find(name), None)
            profiles[clean_name(name)] = design

        self._change(edit)

    def rename(self, old: str, new: str) -> None:
        def edit(profiles):
            if old in profiles:
                profiles[clean_name(new)] = profiles.pop(old)

        self._change(edit)

    def delete(self, name: str) -> None:
        self._change(lambda profiles: profiles.pop(name, None))
