"""Pagatica's own widgets: the bound-book cover, the editor and the page preview."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QImageReader,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QComboBox,
    QFrame,
    QPlainTextEdit,
    QTextBrowser,
    QToolBar,
    QToolButton,
    QWidget,
)

from .. import spelling
from ..book import Book
from ..formatting import ALIGN_LINE, NOTE_START, UNDERLINED
from ..pictures import CENTER, FULL, IMAGE_TYPES, LEFT, MARK, MAX_WIDTH, MIN_WIDTH, RIGHT
from . import plain_cover, theme

CHAPTER_ID = Qt.ItemDataRole.UserRole
CHAPTER_WORDS = Qt.ItemDataRole.UserRole + 1


class CoverView(QWidget):
    """The book drawn as a bound volume: its cover picture or plain cover, with a spine edge."""

    clicked = Signal()

    def __init__(
        self, width: int, height: int, parent=None, clickable: bool = False, pages: bool = False
    ):
        super().__init__(parent)
        self._pages = pages  # Draw the page block behind the cover, for a large book
        self._edge = max(4, round(width * 0.05)) if pages else 0
        pad = max(4, round(width * 0.12)) if pages else 4
        self.setFixedSize(width + 4 + self._edge + pad, height + 6 + pad)  # Room for the shadow
        self._pad = pad if pages else 0
        self._book_size = QSize(width, height)
        self._pixmap: QPixmap | None = None
        self._book = Book()
        self._clickable = clickable
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_book(self, book: Book) -> None:
        self._book = book
        self._pixmap = None
        cover = book.cover
        if cover and cover.is_file():
            reader = QImageReader(str(cover))
            reader.setAutoTransform(True)
            # Decode at display size only, so a 10 MB cover doesn't sit in memory.
            size = reader.size()
            target = self._book_size * 2
            if size.isValid():
                reader.setScaledSize(
                    size.scaled(target, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
                )
            image = reader.read()
            if not image.isNull():
                self._pixmap = QPixmap.fromImage(image)
        self.update()

    def mousePressEvent(self, event):
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self._book_size.width(), self._book_size.height()
        off = self._pad / 2
        book = QRectF(1 + off, 1 + off / 2, w, h)
        path = QPainterPath()
        path.addRoundedRect(book, 3, 3)

        # Soft neutral shadow under the book; wider and softer for a large book
        shadow = QColor(0, 0, 0, 40 if not theme.is_dark() else 90)
        layers = ((3, 0.35), (2, 0.6), (1, 1.0))
        if self._pages:
            layers = ((10, 0.12), (7, 0.2), (4, 0.35), (2, 0.6), (1, 1.0))
        for i, alpha in layers:
            c = QColor(shadow)
            c.setAlphaF(shadow.alphaF() * alpha)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(book.adjusted(0, 0, self._edge, 0).translated(i * 0.6, i), 3, 3)

        if self._pages:  # The page block shows past the fore-edge of the cover
            block = book.adjusted(4, 3, self._edge, -3)
            paper = QColor("#f3eee3") if not theme.is_dark() else QColor("#d9d3c6")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(paper)
            p.drawRoundedRect(block, 2, 2)
            line = QColor(0, 0, 0, 34)
            p.setPen(line)
            x = book.right() + 1.5
            while x < block.right() - 0.5:
                p.drawLine(QPointF(x, block.top() + 1), QPointF(x, block.bottom() - 1))
                x += 1.5

        spine = max(3.0, w * 0.06)
        p.save()
        p.setClipPath(path)
        if self._pixmap:
            pm = self._pixmap
            scale = max(w / pm.width(), h / pm.height())
            sw, sh = pm.width() * scale, pm.height() * scale
            p.drawPixmap(
                QRectF(book.left() + (w - sw) / 2, book.top() + (h - sh) / 2, sw, sh),
                pm,
                QRectF(pm.rect()),
            )
        else:
            plain_cover.paint(p, book, self._book, spine)
        # Spine: a darker band with a thin highlight where the cover hinges.
        p.fillRect(QRectF(book.left(), book.top(), spine, h), QColor(0, 0, 0, 46))
        p.fillRect(QRectF(book.left() + spine, book.top(), 1, h), QColor(255, 255, 255, 60))
        p.restore()
        edge = QColor(0, 0, 0, 40)
        p.setPen(edge)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


class ColourDot(QAbstractButton):
    """One colour of the plain cover. A ring marks the chosen one."""

    def __init__(self, key: str, look: plain_cover.Colour, parent=None):
        super().__init__(parent)
        self.key, self.look = key, look
        self.setCheckable(True)
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(look.name)
        self.setAccessibleName(f"{look.name} cover")

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = theme.colors()
        centre = QPointF(self.width() / 2, self.height() / 2)
        p.setPen(QPen(QColor(128, 128, 128, 110), 1))  # Shows the edge on light and dark
        p.setBrush(QColor(self.look.cloth))
        p.drawEllipse(centre, 8.5, 8.5)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if self.isChecked():
            p.setPen(QPen(QColor(c.ink), 1.5))
            p.drawEllipse(centre, 11.5, 11.5)
        elif self.hasFocus() or self.underMouse():
            p.setPen(QPen(QColor(c.muted), 1))
            p.drawEllipse(centre, 11.5, 11.5)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


def _units(text: str) -> int:
    """The length as Qt counts it: an emoji is two."""
    return len(text) + sum(ch > "\uffff" for ch in text)


class FormatBar(QToolBar):
    """A toolbar whose button for what doesn't fit is as wide as the others.

    Qt makes that button 12 to 16 pixels wide, which leaves its arrow next to no room."""

    MORE = 26
    more: QToolButton | None = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.more = self.findChild(QToolButton, "qt_toolbar_ext_button")
        self.more.setToolTip("More formatting")

    def event(self, event):
        done = super().event(event)
        if self.more is None:  # Still being made
            return done
        # Qt makes room for its own narrow size only. The margin keeps the rest free.
        room = max(0, self.MORE - self.more.sizeHint().width())
        if self.layout().contentsMargins().right() != room:  # Each new style resets it
            self.layout().setContentsMargins(0, 0, room, 0)
        if self.more.x() != self.width() - self.MORE:  # Qt puts it partly outside the bar
            self.more.setGeometry(self.width() - self.MORE, 0, self.MORE, self.height())
        return done


# What the highlighter keeps about each line, added together.
FENCED, NOTE, GAP = 1, 2, 4  # In a code block, in a footnote's note, a blank line after a note


class MarkdownHighlighter(QSyntaxHighlighter):
    """Quiet Markdown hints: headings weigh more, markup characters and footnotes fade back."""

    _heading = re.compile(r"^(#{1,6})\s.*$")
    _emphasis = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1|(\*|_)(?=\S)(.+?)(?<=\S)\3")
    _link = re.compile(r"!?\[[^\]]*\]\([^)]*\)(?:\{[^}]*\})?")
    _quote = re.compile(r"^>\s?")
    _footnote = re.compile(r"\[\^([^\]]+)\]")

    def __init__(self, document, enabled: bool = True):
        super().__init__(document)
        self.enabled = enabled
        self.right = None  # Says if a word is spelled right; None turns spell check off

    def highlightBlock(self, text: str):
        fenced = False
        if self.enabled:
            before = max(self.previousBlockState(), 0)
            inside = bool(before & FENCED)
            fence = text.lstrip().startswith(("```", "~~~"))
            note = self._note_state(text, before, inside)
            self.setCurrentBlockState(int(inside != fence) | note)
            fenced = inside or fence
            self._markup(text)
            if note & NOTE:
                self._fade(text)
            if not fenced:
                self._footnotes(text)
        else:
            self.setCurrentBlockState(0)
        if self.right and text and not fenced:
            self._spelling(text)

    @staticmethod
    def _note_state(text: str, before: int, fenced: bool) -> int:
        """If the line belongs to a note, by the same rules as formatting._definitions."""
        if not text.strip():
            return GAP if before & (NOTE | GAP) else 0
        if not fenced and NOTE_START.match(text):
            return NOTE
        indented = text.startswith(("    ", "\t"))
        return NOTE if before & NOTE or (before & GAP and indented) else 0

    def _fade(self, text: str):
        """Makes a note's words quieter than the chapter's. Keeps bold, italic and markup."""
        for i in range(_units(text)):
            fmt = self.format(i)
            if not fmt.hasProperty(QTextFormat.Property.ForegroundBrush):
                fmt.setForeground(theme.secondary_text())
                self.setFormat(i, 1, fmt)

    def _spelling(self, text: str):
        spans = spelling.mistakes(text, self.right, self.enabled)
        if not spans:
            return
        wide = [i for i, ch in enumerate(text) if ch > "\uffff"]  # Qt counts these twice
        colour = QColor(theme.colors().error)
        for a, b in spans:
            shift = sum(i < a for i in wide)
            for i in range(a + shift, b + shift):  # Keeps bold, italic and colour as they are
                fmt = self.format(i)
                fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
                fmt.setUnderlineColor(colour)
                self.setFormat(i, 1, fmt)

    def _paint(self, text: str, start: int, end: int, fmt: QTextCharFormat):
        self.setFormat(_units(text[:start]), _units(text[start:end]), fmt)

    def _footnotes(self, text: str):
        """Small and raised like the number in the book: gold, with faded brackets."""
        for m in self._footnote.finditer(text):
            for start, end, colour in (
                (m.start(), m.start(1), theme.markup_color()),
                (m.start(1), m.end(1), QColor(theme.colors().accent_ink)),
                (m.end(1), m.end(), theme.markup_color()),
            ):
                fmt = self.format(_units(text[:start]))
                fmt.setForeground(colour)
                fmt.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignSuperScript)
                self._paint(text, start, end, fmt)

    def _markup(self, text: str):
        muted = QTextCharFormat()
        muted.setForeground(theme.markup_color())
        m = self._heading.match(text)
        if m:
            heading = QTextCharFormat()
            heading.setFontWeight(QFont.Weight.DemiBold)
            self._paint(text, 0, len(text), heading)
            muted_heading = QTextCharFormat(heading)
            muted_heading.setForeground(theme.secondary_text())
            self._paint(text, 0, m.end(1), muted_heading)
            return
        if ALIGN_LINE.match(text):
            self._paint(text, 0, len(text), muted)
            return
        q = self._quote.match(text)
        if q:
            self._paint(text, 0, q.end(), muted)
        for m in self._emphasis.finditer(text):
            strong = m.group(1) is not None
            marker = len(m.group(1) or m.group(3))
            fmt = QTextCharFormat()
            if strong:
                fmt.setFontWeight(QFont.Weight.DemiBold)
            else:
                fmt.setFontItalic(True)
            self._paint(text, m.start(), m.end(), fmt)
            self._paint(text, m.start(), m.start() + marker, muted)
            self._paint(text, m.end() - marker, m.end(), muted)
        for m in UNDERLINED.finditer(text):
            self._paint(text, m.start(), m.start(1), muted)
            self._paint(text, m.end(1), m.end(), muted)
            for i in range(_units(text[: m.start(1)]), _units(text[: m.end(1)])):
                fmt = self.format(i)  # Keeps bold and italic as they are
                fmt.setFontUnderline(True)
                self.setFormat(i, 1, fmt)
        for m in self._link.finditer(text):
            self._paint(text, m.start(), m.end(), muted)


def local_files(mime) -> list[Path]:
    return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile()]


def picture_files(mime) -> list[Path]:
    """The files in a drop or paste, if every one of them is a picture."""
    files = local_files(mime)
    return files if all(f.suffix.lower() in IMAGE_TYPES for f in files) else []


class ChapterEditor(QPlainTextEdit):
    """The writing surface: a centred column about 70 characters wide."""

    MAX_COLUMN = 720
    column_changed = Signal(int)  # Side margin in pixels, so the title can line up
    pictures_added = Signal(list)  # Picture files dropped or pasted
    menu_opening = Signal(object, object)  # The right-click menu, the cursor under the mouse
    image_pasted = Signal(QImage)  # A copied picture that has no file

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(True)
        font = theme.with_symbols(theme.ui_font(delta=1))
        self.setFont(font)
        self.document().setDocumentMargin(4)
        self.takes_pictures = True  # Off for plain text chapters
        self.set_automatic(False)
        # A line can come or go without a change to the text beside it.
        self.textChanged.connect(self.viewport().update)

    def note_lines(self) -> list[float]:
        """The heights in view where the chapter's text and its footnotes meet."""
        found = []
        block = self.firstVisibleBlock()
        above = block.previous()
        while above.isValid() and not above.text().strip():
            above = above.previous()
        offset, bottom = self.contentOffset(), self.viewport().height()
        while block.isValid():
            rect = self.blockBoundingGeometry(block).translated(offset)
            if block.text().strip():
                notes = [max(b.userState(), 0) & NOTE for b in (above, block) if b.isValid()]
                if len(notes) == 2 and notes[0] != notes[1]:
                    end = self.blockBoundingGeometry(above).translated(offset).bottom()
                    found.append((end + rect.top()) / 2)
                above = block
            if rect.top() > bottom:
                break
            block = block.next()
        return found

    def paintEvent(self, event):
        super().paintEvent(event)
        lines = self.note_lines()
        if lines:
            p = QPainter(self.viewport())
            p.setPen(QPen(QColor(theme.colors().line), 1))
            margin = self.document().documentMargin()
            for y in lines:
                y = int(y) + 0.5  # On the middle of a pixel, so the line stays sharp
                p.drawLine(QPointF(margin, y), QPointF(self.viewport().width() - margin, y))

    def set_automatic(self, on: bool) -> None:
        """An automatic page has no text to edit, so the editor says where it comes from."""
        self.setReadOnly(on)
        self.setPlaceholderText(
            "Pagatica fills in this page. It lists your chapters by title, in order, and follows "
            "every change. You can change the title above."
            if on
            else "Write here. Use # for a heading, *italic*, **bold**, and * * * for a scene break."
        )

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu(event.pos())
        self.menu_opening.emit(menu, self.cursorForPosition(event.pos()))
        menu.exec(event.globalPos())
        menu.deleteLater()

    def canInsertFromMimeData(self, source) -> bool:
        if local_files(source):  # Other files go to the window, which imports chapters
            return self.takes_pictures and bool(picture_files(source))
        if source.hasImage() and not source.hasText():
            return self.takes_pictures
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if local_files(source):
            if self.takes_pictures and picture_files(source):
                self.pictures_added.emit(picture_files(source))
        elif source.hasImage() and not source.hasText():
            image = QImage(source.imageData())
            if self.takes_pictures and not image.isNull():
                self.image_pasted.emit(image)
        else:
            super().insertFromMimeData(source)

    def resizeEvent(self, event):
        side = max(24, (self.width() - self.MAX_COLUMN) // 2)
        self.setViewportMargins(side, 20, side, 20)
        self.column_changed.emit(side)
        super().resizeEvent(event)


SNAP_WIDTHS = (25, 33, 50, 67, 75, 100)
SNAP_REACH = 2.5  # Percent either side of a snap width that pulls the size to it
HANDLE = 8
SIDE_NAMES = {LEFT: "Left", CENTER: "Centre", RIGHT: "Right", FULL: "Full width"}


@dataclass
class _Shown:
    """A picture on the preview page."""

    line: int  # Its line in the chapter's text
    rect: QRectF  # In the viewport
    position: str


@dataclass
class _Drag:
    pic: _Shown
    start: QPointF
    corner: int | None  # None moves the picture; 0-3 resize from that corner
    now: QPointF
    active: bool = False


class StillCombo(QComboBox):
    """A list that the scroll wheel passes over, so scrolling the page never changes the choice.
    The app's style sheet hides the arrow of every list, so this one draws its own."""

    def paintEvent(self, event):
        super().paintEvent(event)
        c = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(c.ink2 if self.isEnabled() else c.muted), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        x, y = self.width() - 16, self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])

    def wheelEvent(self, event):
        event.ignore()


def scene_break_image(name: str, em: float, ink: str, ratio: float) -> QImage:
    """A scene break as the book's stylesheet draws it. em: the text size in pixels."""
    w, h = 7.4 * em, em
    image = QImage(round(w * ratio), round(h * ratio), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(ink), 1))
    x, y = w / 2, int(h / 2) + 0.5  # On the middle of a pixel, so thin lines stay sharp

    def lines(inner: float) -> None:
        for side in (-1, 1):
            p.drawLine(QPointF(x + side * inner * em, y), QPointF(x + side * (inner + 2.5) * em, y))

    def diamond(at: float, r: float) -> None:
        cx, r = x + at * em, r * em
        p.drawPolygon(
            [QPointF(cx, y - r), QPointF(cx + r, y), QPointF(cx, y + r), QPointF(cx - r, y)]
        )

    if name == "line":
        p.drawLine(QPointF(x - 2 * em, y), QPointF(x + 2 * em, y))
    elif name == "circle":
        lines(0.7)
        p.drawEllipse(QPointF(x, y), 0.2 * em + 0.5, 0.2 * em + 0.5)
    else:
        if name != "diamonds":
            lines(0.7 if name == "diamond" else 1.1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ink))
        if name == "diamond":
            diamond(0, 0.28)
        elif name == "diamonds":
            for at in (-1.2, 0, 1.2):
                diamond(at, 0.24)
        else:
            for at in (-0.5, 0, 0.5):
                p.drawEllipse(QPointF(x + at * em, y), 0.1 * em, 0.1 * em)
    p.end()
    return image


class PageView(QTextBrowser):
    """The preview page. Pictures are scaled down to the page width, and while writing they can
    be dragged to another paragraph or side, or resized from a corner."""

    picture_clicked = Signal(int)  # Line
    picture_placed = Signal(int, object, bool, str)  # Line, paragraph's line or None, after, side
    picture_sized = Signal(int, int)  # Line, percent

    width_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(32)
        self.pictures_move = False  # On in Write, where the text can be changed
        self.selected_line: int | None = None
        self._positions: dict[int, str] = {}
        self._paragraphs: list[tuple[int, int, bool]] = []  # Block number, line, one block
        self._hover: int | None = None
        self._drag: _Drag | None = None
        self.viewport().setMouseTracking(True)
        self._scroll_timer = QTimer(self, interval=30)
        self._scroll_timer.timeout.connect(self._drag_scroll)

    def loadResource(self, kind, url: QUrl):
        if url.scheme() == "scene":  # scene:name/text size/colour
            name, em, ink = url.path().split("/")
            return scene_break_image(name, float(em), f"#{ink}", self.devicePixelRatioF())
        if kind == int(QTextDocument.ResourceType.ImageResource) and url.isLocalFile():
            limit = self.text_width()
            if url.path().lower().endswith(".svg"):
                return self._drawn(url.toLocalFile(), limit)
            image = QImage(url.toLocalFile())
            if not image.isNull():
                if image.width() > limit:
                    ratio = self.devicePixelRatioF()
                    image = image.scaledToWidth(
                        int(limit * ratio), Qt.TransformationMode.SmoothTransformation
                    )
                    image.setDevicePixelRatio(ratio)
                return image
        return super().loadResource(kind, url)

    def text_width(self) -> int:
        return max(80, int(self.viewport().width() - 2 * self.document().documentMargin()))

    def _drawn(self, path: str, limit: int) -> QImage:
        """An SVG drawn at the page's width, so it stays sharp at any size it is placed at."""
        reader = QImageReader(path)
        natural = reader.size()
        if natural.width() < 1 or natural.height() < 1:
            return QImage()
        pixels = max(1, round(limit * self.devicePixelRatioF()))
        reader.setScaledSize(
            QSize(pixels, max(1, round(pixels * natural.height() / natural.width())))
        )
        image = reader.read()
        image.setDevicePixelRatio(pixels / min(limit, natural.width()))
        return image

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.width_changed.emit()

    # ---- Pictures under the mouse ---------------------------------------------------------------

    def show_chapter(self, page_html: str, positions: dict[int, str]) -> None:
        """Sets the page. positions: each picture's line in the text and its side."""
        self._end_drag()
        self.setHtml(page_html)
        self._positions = positions
        self._paragraphs = []
        doc = self.document()
        block = doc.begin()
        while block.isValid():
            for m in reversed(list(MARK.finditer(block.text()))):
                self._paragraphs.append((block.blockNumber(), int(m[1]), bool(m[2])))
                cur = QTextCursor(block)
                text = block.text()
                start = m.start() - (m.start() > 0 and text[m.start() - 1] == " ")
                cur.setPosition(block.position() + _units(text[:start]))
                cur.setPosition(block.position() + _units(text[: m.end()]), cur.MoveMode.KeepAnchor)
                cur.removeSelectedText()
            block = block.next()

    def set_type(self, heading_px: int, justify: bool) -> None:
        """Sets the chapter heading's size and justified text, which Qt ignores in a stylesheet."""
        size = QTextFormat.Property.FontPixelSize
        block = self.document().begin()
        while block.isValid():
            fmt = block.blockFormat()
            cur = QTextCursor(block)
            if fmt.headingLevel() == 1:
                spans, it = [], block.begin()
                while not it.atEnd():
                    f = it.fragment()
                    spans.append((f.position(), f.length(), f.charFormat()))
                    it += 1
                for at, length, char in spans:
                    if char.isImageFormat():
                        continue
                    char.clearProperty(QTextFormat.Property.FontSizeAdjustment)
                    char.setProperty(size, heading_px)
                    cur.setPosition(at)
                    cur.setPosition(at + length, cur.MoveMode.KeepAnchor)
                    cur.setCharFormat(char)
            elif (
                justify
                and not fmt.headingLevel()
                and not fmt.nonBreakableLines()
                and not fmt.hasProperty(QTextFormat.Property.BlockAlignment)
            ):
                fmt.setAlignment(Qt.AlignmentFlag.AlignJustify)
                cur.setBlockFormat(fmt)
            block = block.next()
        # Qt lays out a long page in steps. The changes above and in show_chapter stop that, and
        # what they didn't touch, such as a scene break, stays blank. So lay it all out again.
        self.document().markContentsDirty(0, self.document().characterCount())

    def _shown(self) -> list[_Shown]:
        found = []
        block = self.document().begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fmt = it.fragment().charFormat()
                if fmt.isImageFormat() and fmt.anchorHref().startswith("picture:"):
                    line = int(fmt.anchorHref()[8:])
                    img = fmt.toImageFormat()
                    res = self.document().resource(
                        QTextDocument.ResourceType.ImageResource, QUrl(img.name())
                    )
                    if isinstance(res, QImage) and not res.isNull():
                        size = res.deviceIndependentSize()
                        w = img.width() or size.width()
                        cur = QTextCursor(self.document())
                        cur.setPosition(it.fragment().position())
                        at = self.cursorRect(cur)
                        rect = QRectF(at.x(), at.y(), w, w * size.height() / size.width())
                        found.append(_Shown(line, rect, self._positions.get(line, "")))
                it += 1
            block = block.next()
        return found

    def _column(self) -> QRectF:
        return QRectF(
            self.document().documentMargin(), 0, self.text_width(), self.viewport().height()
        )

    @staticmethod
    def _corners(r: QRectF) -> list[QPointF]:
        return [r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()]

    def _picture_at(self, pos: QPointF) -> tuple[_Shown | None, int | None]:
        for pic in self._shown() if self.pictures_move else []:
            for i, c in enumerate(self._corners(pic.rect)):
                if abs(c.x() - pos.x()) <= HANDLE and abs(c.y() - pos.y()) <= HANDLE:
                    return pic, i
            if pic.rect.contains(pos):
                return pic, None
        return None, None

    def _slots(self) -> list[tuple[float, int, bool]]:
        """Where a picture can be dropped: (y in the viewport, paragraph's line, after it)."""
        layout, doc = self.document().documentLayout(), self.document()
        top = self.verticalScrollBar().value()
        slots = []
        for number, line, single in self._paragraphs:
            r = layout.blockBoundingRect(doc.findBlockByNumber(number))
            if single:
                slots.append((r.top() - top, line, False))
            slots.append((r.bottom() - top, line, True))
        return slots

    def _target(self) -> tuple[tuple[float, int, bool] | None, str]:
        """The nearest gap between paragraphs, and the side for this third of the page."""
        d = self._drag
        slots = self._slots()
        slot = min(slots, key=lambda s: abs(s[0] - d.now.y())) if slots else None
        if d.pic.rect.top() <= d.now.y() <= d.pic.rect.bottom():
            slot = None  # Still beside its own place: only the side changes
        if d.pic.position == FULL:
            return slot, FULL
        col = self._column()
        third = (d.now.x() - col.left()) / col.width() * 3
        return slot, LEFT if third < 1 else RIGHT if third > 2 else CENTER

    def _new_width(self) -> int:
        """The width the dragged corner asks for, in percent, pulled to a round size nearby."""
        d, col = self._drag, self._column()
        moved = d.now.x() - d.start.x()
        if d.corner in (0, 3):
            moved = -moved
        if d.pic.position not in (LEFT, RIGHT):
            moved *= 2  # A centred picture grows on both sides
        percent = 100 * (d.pic.rect.width() + moved) / col.width()
        near = min(SNAP_WIDTHS, key=lambda s: abs(s - percent))
        if abs(near - percent) <= SNAP_REACH:
            percent = near
        return int(max(MIN_WIDTH, min(MAX_WIDTH, round(percent))))

    def _placed_rect(self, side: str, width: float, top: float, ratio: float) -> QRectF:
        col = self._column()
        x = {LEFT: col.left(), RIGHT: col.right() - width}.get(
            side, col.left() + (col.width() - width) / 2
        )
        return QRectF(x, top, width, width * ratio)

    def _end_drag(self) -> None:
        self._drag = None
        self._scroll_timer.stop()
        self.viewport().unsetCursor()
        self.viewport().update()

    def _drag_scroll(self) -> None:
        """Scrolls while a picture is held near the top or bottom edge."""
        d = self._drag
        if not d or not d.active or d.corner is not None:
            return
        y, h = d.now.y(), self.viewport().height()
        step = -8 if y < 28 else 8 if y > h - 28 else 0
        bar = self.verticalScrollBar()
        before = bar.value()
        bar.setValue(before + step)
        d.pic.rect.translate(0, before - bar.value())
        self.viewport().update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pic, corner = self._picture_at(event.position())
            if pic:
                self._drag = _Drag(pic, event.position(), corner, event.position())
                self.setFocus()  # So Escape can call the drag off
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        d = self._drag
        if d is None:
            if not event.buttons():
                pic, corner = self._picture_at(event.position())
                line = pic.line if pic else None
                if line != self._hover:
                    self._hover = line
                    self.viewport().update()
                if pic:
                    shapes = (Qt.CursorShape.SizeFDiagCursor, Qt.CursorShape.SizeBDiagCursor)
                    self.viewport().setCursor(
                        Qt.CursorShape.OpenHandCursor if corner is None else shapes[corner % 2]
                    )
                    return
            super().mouseMoveEvent(event)
            return
        d.now = event.position()
        far = (d.now - d.start).manhattanLength() >= QApplication.startDragDistance()
        if far and not d.active:
            d.active = True
            if d.corner is None:
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                self._scroll_timer.start()
        self.viewport().update()

    def mouseReleaseEvent(self, event):
        d = self._drag
        if d is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        d.now = event.position()
        if not d.active:
            self._end_drag()
            self.picture_clicked.emit(d.pic.line)
        elif d.corner is not None:
            percent = self._new_width()
            self._end_drag()
            self.picture_sized.emit(d.pic.line, percent)
        else:
            slot, side = self._target()
            self._end_drag()
            _y, line, after = slot or (0, None, True)
            self.picture_placed.emit(d.pic.line, line, after, side)

    def leaveEvent(self, event):
        self._hover = None
        self.viewport().update()
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if self._drag and event.key() == Qt.Key.Key_Escape:
            self._end_drag()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.pictures_move:
            return
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(theme.colors().accent)
        d = self._drag
        if d and d.active:
            self._paint_drag(p, d, accent)
            return
        for pic in self._shown():
            if pic.line in (self._hover, self.selected_line):
                p.setPen(accent)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(pic.rect)
                p.setBrush(QColor(theme.colors().paper))
                for c in self._corners(pic.rect):
                    p.drawRect(QRectF(c.x() - 3.5, c.y() - 3.5, 7, 7))

    def _paint_drag(self, p: QPainter, d: _Drag, accent: QColor) -> None:
        col, old = self._column(), d.pic.rect
        ratio = old.height() / old.width()
        if d.corner is not None:
            percent = self._new_width()
            box = self._placed_rect(d.pic.position, col.width() * percent / 100, old.top(), ratio)
            label = f"{percent}%"
        else:
            slot, side = self._target()
            top = slot[0] if slot else old.top()
            box = self._placed_rect(side, old.width(), top, ratio)
            label = SIDE_NAMES[side]
            if slot:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(accent)
                p.drawRect(QRectF(col.left(), top - 1, col.width(), 2))
        fill = QColor(accent)
        fill.setAlphaF(0.22)
        p.setPen(accent)
        p.setBrush(fill)
        p.drawRect(box)
        p.setFont(theme.ui_font(delta=-1, weight=QFont.Weight.DemiBold))
        fm = p.fontMetrics()
        tag = QRectF(0, 0, fm.horizontalAdvance(label) + 12, fm.height() + 4)
        tag.moveCenter(box.center())
        shown = QRectF(self.viewport().rect()).adjusted(2, 2, -2, -2)
        tag.moveTop(max(shown.top(), min(tag.top(), shown.bottom() - tag.height())))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(accent)
        p.drawRoundedRect(tag, 4, 4)
        p.setPen(QColor("#141416"))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, label)
