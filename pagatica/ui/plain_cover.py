"""The cover of a book without a cover picture: its title, subtitle and authors on plain cloth.
The window shows it and the EPUB carries it, so both come from here."""

from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from ..book import Book
from ..check import RECOMMENDED_COVER
from ..matter import author_names
from . import theme


@dataclass(frozen=True)
class Colour:
    name: str
    cloth: str
    ink: str  # At least 4.5 : 1 on the cloth


# The same in dark mode: the cover belongs to the book, not to the window. The first is the default.
COLOURS = {
    "": Colour("Linen", "#e9e4da", "#2b2722"),
    "blush": Colour("Blush", "#e2c3b7", "#3a2420"),
    "mustard": Colour("Mustard", "#cfa24a", "#2b2010"),
    "terracotta": Colour("Terracotta", "#a4482f", "#fdf1e6"),
    "burgundy": Colour("Burgundy", "#5b1f2c", "#f3e4d8"),
    "forest": Colour("Forest", "#24422f", "#ece6d4"),
    "navy": Colour("Navy", "#1f3249", "#ece6d8"),
    "charcoal": Colour("Charcoal", "#2b2b2e", "#e9e4da"),
}
FONT = "literata"  # Bundled, so the cover looks the same on every system

_CENTRED = Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap
_TOP = _CENTRED | Qt.AlignmentFlag.AlignTop
_BOTTOM = _CENTRED | Qt.AlignmentFlag.AlignBottom


def colour(book: Book) -> Colour:
    """The book's colour, or the default for one that this version doesn't know."""
    return COLOURS.get(book.cover_colour, COLOURS[""])


def paint(p: QPainter, cover: QRectF, book: Book, spine: float = 0) -> None:
    """Draws the cover. The text is centred on what a spine this wide leaves of it."""
    w, h = cover.width(), cover.height()
    small = w < 100  # Only the title is big enough to read
    family = theme.book_font_family(book.font) or theme.book_font_family(FONT)
    family = family or theme.serif_family()

    def font(size: float, italic: bool = False) -> QFont:
        f = theme.with_symbols(QFont(family))
        f.setPixelSize(max(1, round(size)))
        f.setItalic(italic)
        return f

    def fit(text: str, size: float, room: QRectF, flags, italic: bool = False) -> QRectF:
        """Sets the largest font up to this size that fits the room. Returns the text's place."""
        while True:
            p.setFont(font(size, italic))
            used = p.boundingRect(room, flags, text)
            if size < 2 or (used.width() <= room.width() + 1 and used.height() <= room.height()):
                return used
            size *= 0.92

    look = colour(book)
    p.fillRect(cover, QColor(look.cloth))
    p.setPen(QColor(look.ink))
    inner = cover.adjusted(spine + w * 0.09, h * 0.16, -w * 0.09, -h * 0.09)

    room = QRectF(inner.topLeft(), inner.size())
    room.setHeight(h * (0.6 if small else 0.36))
    title = book.display_title()
    used = fit(title, max(9, w * 0.13), room, _TOP)  # 9 px is the smallest that reads
    p.drawText(room, _TOP, title)
    bottom = used.bottom()

    subtitle = book.subtitle.strip()
    if subtitle and not small:
        room = QRectF(inner.left(), bottom + h * 0.02, inner.width(), h * 0.16)
        used = fit(subtitle, w * 0.075, room, _TOP, italic=True)
        p.drawText(room, _TOP, subtitle)
        bottom = used.bottom()

    rule = QRectF(0, bottom + h * 0.05, w * 0.2, max(1.0, w * 0.005))
    rule.moveLeft(inner.center().x() - rule.width() / 2)
    p.fillRect(rule, QColor(look.ink))

    # Names stay whole: a line breaks only between them
    authors = author_names(replace(book, author=book.author.replace(" ", "\u00a0")))
    if authors and not small:
        room = QRectF(inner.left(), inner.bottom() - h * 0.13, inner.width(), h * 0.13)
        fit(authors, w * 0.075, room, _BOTTOM)
        p.drawText(room, _BOTTOM, authors)


def png(book: Book) -> bytes:
    """The cover as a picture for the EPUB. Needs a QGuiApplication, for the fonts."""
    image = QImage(*RECOMMENDED_COVER, QImage.Format.Format_RGB32)
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    paint(p, QRectF(image.rect()), book)
    p.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())
