"""Book fonts: open-licence (SIL OFL) fonts bundled with the app and embedded in the EPUB.

Each font lives in assets/fonts/<key>/ as Regular, Italic, Bold and BoldItalic (.ttf or .otf),
with its OFL.txt. Lora, Libre Baskerville, Merriweather and OpenDyslexic have a Reserved Font
Name, so their files are the authors' own static fonts, unchanged. The other Google Fonts
families were turned into static fonts from their variable fonts (no Reserved Font Name).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .paths import asset

VARIANTS = ("Regular", "Italic", "Bold", "BoldItalic")
# CSS weight and style for each variant.
VARIANT_CSS = {
    "Regular": ("normal", "normal"),
    "Italic": ("normal", "italic"),
    "Bold": ("bold", "normal"),
    "BoldItalic": ("bold", "italic"),
}
MEDIA_TYPES = {".ttf": "font/ttf", ".otf": "font/otf"}


@dataclass(frozen=True)
class BookFont:
    key: str
    name: str
    summary: str
    generic: str  # CSS fallback family: "serif" or "sans-serif"

    def folder(self) -> Path:
        return asset("fonts", self.key)

    def file(self, variant: str) -> Path:
        folder = self.folder()
        for ext in MEDIA_TYPES:
            path = folder / f"{variant}{ext}"
            if path.is_file():
                return path
        raise FileNotFoundError(f"{self.name} {variant} is missing from {folder}")


FONTS: dict[str, BookFont] = {
    f.key: f
    for f in (
        BookFont("literata", "Literata", "Serif made for ebooks", "serif"),
        BookFont("ebgaramond", "EB Garamond", "Classic book serif", "serif"),
        BookFont("librebaskerville", "Libre Baskerville", "Wide, sturdy serif", "serif"),
        BookFont("crimsonpro", "Crimson Pro", "Old-style book serif", "serif"),
        BookFont("lora", "Lora", "Calligraphic serif", "serif"),
        BookFont("merriweather", "Merriweather", "Serif for screens; larger file", "serif"),
        BookFont("sourceserif4", "Source Serif 4", "Clear modern serif", "serif"),
        BookFont("alegreya", "Alegreya", "Lively literary serif", "serif"),
        BookFont("atkinsonhyperlegible", "Atkinson Hyperlegible", "Clear sans serif", "sans-serif"),
        BookFont("opendyslexic", "OpenDyslexic", "For readers with dyslexia", "sans-serif"),
    )
}  # fmt: skip

DEFAULT_FONT = ""  # The reader's own serif or sans serif, as the reading style says.
DEFAULT_NAME = "Reader's default"
DEFAULT_SUMMARY = "The reader's own font, as the reading style says"


def get_font(key: str) -> BookFont | None:
    return FONTS.get(key)


_ITALIC = re.compile(r"<(em|i|cite|blockquote)[\s>]")
_BOLD = re.compile(r"<(strong|b|th)[\s>]")


def variants_used(xhtml_pages: list[str]) -> list[str]:
    """The variants a book needs, so it carries only the font files it uses."""
    text = "\n".join(xhtml_pages)
    italic = bool(_ITALIC.search(text))
    bold = bool(_BOLD.search(text))
    used = ["Regular"]
    if italic:
        used.append("Italic")
    if bold:
        used.append("Bold")
    if italic and bold:
        used.append("BoldItalic")
    return used
