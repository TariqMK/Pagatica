"""The redesigned window's own pieces: chapter cards, the reader preview, style and font cards,
and the bar that shows each chapter by its length."""

from __future__ import annotations

import re
from typing import NamedTuple

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QSlider,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..formatting import ALIGN_LINE
from ..styles import Style, preview_css
from . import theme
from .widgets import PageView

CHAPTER_EXCERPT = Qt.ItemDataRole.UserRole + 2
CHAPTER_NUMBER = Qt.ItemDataRole.UserRole + 4  # Empty for front and back matter
CHAPTER_GROUP = Qt.ItemDataRole.UserRole + 5  # "", or its place in a section, from GROUP_*
CHAPTER_MISSING = Qt.ItemDataRole.UserRole + 3  # How many of its pictures can't be found

GROUP_START, GROUP_INSIDE, GROUP_END, GROUP_ALONE = "start", "inside", "end", "alone"


class Device(NamedTuple):
    """A reader, in logical pixels."""

    name: str
    width: int  # Of the screen
    ratio: float  # Screen height / width
    bezel: int
    corner: int  # Of the body
    margin: int  # Beside the text
    screen_corner: int = 3
    top: int = 0  # Screen kept clear of text, for the island and the round corners
    bottom: int = 0
    island: tuple[int, int, int] | None = None  # Width, height, distance from the top


# The phone has an iPhone's proportions. Its body corner is the screen corner plus the bezel, so
# the two curves share a centre and the bezel is equally wide all the way round.
DEVICES = {
    "phone": Device("Phone", 236, 2.17, 9, 42, 16, 33, 36, 14, (74, 21, 8)),
    "ereader": Device("E-reader", 300, 1.36, 16, 14, 22),
    "tablet": Device("Tablet", 400, 1.33, 14, 18, 30),
}
DEFAULT_DEVICE = "ereader"


def _shadow(p: QPainter, rect: QRectF, radius: float, strength: float) -> None:
    """A soft neutral shadow under a rect: a few widening, fading layers."""
    p.setPen(Qt.PenStyle.NoPen)
    for i, a in enumerate((0.05, 0.05, 0.06, 0.08)):
        grow = (4 - i) * 2.5
        p.setBrush(QColor(0, 0, 0, round(255 * a * strength)))
        p.drawRoundedRect(
            rect.adjusted(-grow, -grow + 3, grow, grow + 5), radius + grow, radius + grow
        )


# ---- Chapter cards ----------------------------------------------------------------------------


class ChapterCardDelegate(QStyledItemDelegate):
    """A chapter as a small page: its title and how it opens, with its number underneath."""

    CARD = QSize(78, 92)
    family = "serif"  # The book's preview family, set by the window

    def sizeHint(self, option, index):
        return QSize(self.CARD.width() + 12, self.CARD.height() + 30)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index):
        c = theme.colors()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        r = option.rect
        card = QRectF(r.left() + 6, r.top() + 8, self.CARD.width(), self.CARD.height())
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        group = index.data(CHAPTER_GROUP) or ""
        is_section = group in (GROUP_START, GROUP_ALONE)
        if group:
            self._paint_band(p, QRectF(r), group)
        _shadow(p, card, 3, 0.55 if not theme.is_dark() else 1.4)
        p.setBrush(QColor(c.paper))
        if selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(card, 3, 3)
            p.setPen(theme.qc(c.accent))
            p.setBrush(Qt.BrushStyle.NoBrush)
            pen = p.pen()
            pen.setWidthF(2)
            p.setPen(pen)
            p.drawRoundedRect(card.adjusted(-1, -1, 1, 1), 4, 4)
        else:
            edge = theme.mix(c.hair, c.ink, 0.25 if hover else 0.0)
            p.setPen(edge)
            p.drawRoundedRect(card, 3, 3)

        ink = QColor(c.paper_ink)
        title = index.data(Qt.ItemDataRole.DisplayRole) or "Untitled chapter"
        tf = QFont(self.family)
        tf.setPixelSize(8)
        p.setFont(tf)
        p.setPen(ink)
        inner = card.adjusted(7, 9, -7, -6)
        fm = QFontMetricsF(tf)
        if is_section:  # A title in the middle of its page, as it is in the book
            for px in (10, 9, 8, 7, 6):  # Small enough for the longest word
                tf.setPixelSize(px)
                fm = QFontMetricsF(tf)
                if all(fm.horizontalAdvance(word) <= inner.width() for word in title.split()):
                    break
            p.setFont(tf)
            p.drawText(inner, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, title)
        else:
            p.drawText(
                QRectF(inner.left(), inner.top(), inner.width(), fm.height()),
                Qt.AlignmentFlag.AlignHCenter,
                fm.elidedText(title, Qt.TextElideMode.ElideRight, inner.width()),
            )
        excerpt = "" if is_section else index.data(CHAPTER_EXCERPT) or ""
        if excerpt:
            ef = QFont(self.family)
            ef.setPixelSize(5)
            p.setFont(ef)
            p.setPen(theme.qc(c.paper_ink, 0.62))
            body = QRectF(inner.left(), inner.top() + fm.height() + 5, inner.width(), 0)
            body.setBottom(inner.bottom())
            p.drawText(body, Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, excerpt)

        nf = theme.mono_font()
        nf.setPixelSize(10)
        p.setFont(nf)
        p.setPen(QColor(c.accent_ink if selected else c.muted))
        p.drawText(
            QRectF(card.left(), card.bottom() + 5, card.width(), 14),
            Qt.AlignmentFlag.AlignHCenter,
            f"{index.data(CHAPTER_NUMBER) or ''}",
        )
        if index.data(CHAPTER_MISSING):
            badge = QRectF(card.right() - 11, card.top() - 5, 16, 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c.error))
            p.drawEllipse(badge)
            nf.setBold(True)
            p.setFont(nf)
            p.setPen(QColor(c.paper))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, "!")
        p.restore()

    @staticmethod
    def _paint_band(p: QPainter, r: QRectF, group: str) -> None:
        """The tint behind a section and its chapters. Cards sit edge to edge, so each paints its
        own part and only the first and last have round corners."""
        band = r.adjusted(0, 1, 0, -1)
        shape = QPainterPath()
        left = 0 if group in (GROUP_START, GROUP_ALONE) else 12  # Round corners go out of sight
        right = 0 if group in (GROUP_END, GROUP_ALONE) else 12
        shape.addRoundedRect(band.adjusted(1 - left, 0, right - 1, 0), 7, 7)
        p.save()
        p.setClipRect(r)
        p.fillPath(shape, theme.qc(theme.colors().ink, 0.10 if theme.is_dark() else 0.07))
        p.restore()


class RemoveButton(QToolButton):
    """The minus in the corner of the chapter card under the mouse. The other top corner shows
    the missing-picture badge."""

    remove_requested = Signal(int)  # The card's row
    SIZE = 20

    def __init__(self, cards: QListWidget):
        super().__init__(cards.viewport())
        self.cards, self.row = cards, -1
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # The Book menu does this from the keyboard
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.hide()
        cards.viewport().installEventFilter(self)
        cards.horizontalScrollBar().valueChanged.connect(self.hide)
        cards.model().modelReset.connect(self.hide)
        cards.model().rowsRemoved.connect(self.hide)
        self.clicked.connect(self._clicked)

    def _clicked(self):
        self.hide()
        self.remove_requested.emit(self.row)

    def show_on(self, row: int) -> None:
        item = self.cards.item(row)
        if item is None:
            self.hide()
            return
        self.row = row
        name = f"Remove {item.text()}"
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.move(self.cards.visualItemRect(item).topLeft())
        self.show()
        self.raise_()

    def eventFilter(self, _viewport, event):
        kind = event.type()
        if kind == QEvent.Type.MouseMove and not event.buttons():
            self.show_on(self.cards.indexAt(event.position().toPoint()).row())
        elif kind in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress):
            self.hide()  # A press may start a drag, which would leave the button behind
        return False

    def paintEvent(self, _event):
        c = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        over = self.underMouse() or self.isDown()
        p.setPen(QColor(c.error) if over else theme.mix(c.hair, c.ink, 0.35))
        p.setBrush(QColor(c.error if over else c.card))
        p.drawEllipse(r)
        pen = p.pen()
        pen.setColor(QColor(c.paper if over else c.ink))
        pen.setWidthF(1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        mid = r.center()
        p.drawLine(QPointF(mid.x() - 4, mid.y()), QPointF(mid.x() + 4, mid.y()))


class StripTile(QToolButton):
    """An action beside the chapter cards, the size of one, with a dashed edge.

    The edge is painted here because a style sheet draws a dashed border as separate sides and
    corners, whose dashes don't meet."""

    RADIUS = 6

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setObjectName("tile")
        self.setText(text)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setFixedSize(ChapterCardDelegate.CARD)
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def paintEvent(self, event):
        c = theme.colors()
        hover = self.underMouse()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = QPainterPath()
        edge.addRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.RADIUS, self.RADIUS
        )
        if hover or self.isDown():
            p.fillPath(edge, theme.qc(c.ink, 0.10 if self.isDown() else 0.05))
        pen = QPen(theme.mix(c.line, c.ink, 0.25 if hover else 0.0), 1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        # A whole number of dashes, so the last one meets the first
        step = edge.length() / round(edge.length() / 7)
        pen.setDashPattern([step * 4 / 7, step * 3 / 7])
        p.setPen(pen)
        p.drawPath(edge)
        p.end()
        super().paintEvent(event)  # The icon and label


def excerpt_of(text: str, limit: int = 260) -> str:
    """The opening words of a chapter without Markdown marks, for its card."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "![")) or ALIGN_LINE.match(line):
            continue
        line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)  # Links keep their words
        line = re.sub(r"</?u>", "", line)
        out.append(line.lstrip(">-*0123456789. ").replace("*", "").replace("_", ""))
        if sum(len(x) for x in out) > limit:
            break
    return " ".join(out)[:limit]


# ---- Switches ---------------------------------------------------------------------------------


class Segmented(QFrame):
    """Choices on one track, one of them selected. They take one row, or rows of `columns`."""

    changed = Signal(str)

    def __init__(
        self, choices: list[tuple[str, str]], object_name: str, parent=None, columns: int = 0
    ):
        super().__init__(parent)
        self.setObjectName(object_name)
        row = QGridLayout(self) if columns else QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, QPushButton] = {}
        for key, label in choices:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setAccessibleName(label)
            b.clicked.connect(lambda _c=False, k=key: self.changed.emit(k))
            self.group.addButton(b)
            self.buttons[key] = b
            if columns:
                row.addWidget(b, *divmod(len(self.buttons) - 1, columns))
            else:
                row.addWidget(b)

    def set_current(self, key: str) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)


# ---- Reader preview ---------------------------------------------------------------------------


class ScreenCorners(QWidget):
    """The bezel's inner corners, drawn over the page. The page is a rectangle, and a mask on it
    would leave jagged edges."""

    def __init__(self, frame: DeviceFrame):
        super().__init__(frame)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event):
        frame = self.parent()
        device = DEVICES[frame.device]
        rect = frame.screen_rect.translated(-self.x(), -self.y())
        # Just inside the body, so nothing shows past its own round corners.
        grow, radius = device.bezel - 2, device.corner - 2
        corners = QPainterPath()
        corners.addRoundedRect(rect.adjusted(-grow, -grow, grow, grow), radius, radius)
        screen = QPainterPath()
        screen.addRoundedRect(rect, device.screen_corner, device.screen_corner)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(corners.subtracted(screen), QColor(theme.colors().bezel))


class DeviceFrame(QWidget):
    """A reader drawn around the preview. The screen width changes with the device, so the text
    reflows as it would on that kind of reader. The text size never scales with the drawing."""

    def __init__(self, page: PageView, parent=None):
        super().__init__(parent)
        self.page = page
        page.setParent(self)
        self.corners = ScreenCorners(self)
        self.device = DEFAULT_DEVICE
        self._margins = 1.0
        self.setMinimumSize(220, 300)
        self.screen_rect = QRectF()

    def set_device(self, key: str) -> None:
        self.device = key if key in DEVICES else DEFAULT_DEVICE
        self.set_margins(self._margins)
        self._layout()
        self.update()

    def set_margins(self, scale: float) -> None:
        """The space beside the text, as a multiple of the device's own margin."""
        self._margins = scale
        self.page.document().setDocumentMargin(DEVICES[self.device].margin * scale)

    def resizeEvent(self, event):
        self._layout()
        super().resizeEvent(event)

    def _layout(self) -> None:
        device = DEVICES[self.device]
        bezel = device.bezel
        avail_w, avail_h = self.width() - 24, self.height() - 24
        screen_w = min(device.width, avail_w - 2 * bezel)
        screen_h = min(screen_w * device.ratio, avail_h - 2 * bezel)
        screen_w = max(120, screen_w)
        x = (self.width() - screen_w) / 2
        y = max(12, (self.height() - screen_h) / 2 - 4)
        self.screen_rect = QRectF(x, y, screen_w, screen_h)
        screen = self.screen_rect.toRect()
        self.page.setGeometry(screen.adjusted(0, device.top, 0, -device.bottom))
        self.corners.setGeometry(screen)

    def paintEvent(self, _event):
        c = theme.colors()
        device = DEVICES[self.device]
        bezel, radius = device.bezel, device.corner
        body = self.screen_rect.adjusted(-bezel, -bezel, bezel, bezel)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        _shadow(p, body, radius, 1.0 if not theme.is_dark() else 2.2)
        p.setBrush(QColor(c.bezel))
        p.setPen(theme.mix(c.bezel, "#ffffff", 0.12))
        p.drawRoundedRect(body, radius, radius)
        p.setBrush(QColor(c.paper))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(self.screen_rect, device.screen_corner, device.screen_corner)
        if device.island:
            w, h, top = device.island
            x = self.screen_rect.center().x() - w / 2
            p.setBrush(QColor("#000000"))
            p.drawRoundedRect(QRectF(x, self.screen_rect.top() + top, w, h), h / 2, h / 2)


class ReaderView(QWidget):
    """The preview: a device switch, the reader, a text-size control and a caption."""

    device_changed = Signal(str)
    text_size_changed = Signal(int)

    def __init__(self, page: PageView, parent=None):
        super().__init__(parent)
        self.setObjectName("desk")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(8)
        self.devices = Segmented([(k, v.name) for k, v in DEVICES.items()], "pill")
        self.devices.setToolTip("The width of the reader's screen. The text reflows to fit it.")
        self.devices.changed.connect(self._device)
        top = QHBoxLayout()
        top.addStretch()
        top.addWidget(self.devices)
        top.addStretch()
        layout.addLayout(top)
        self.frame = DeviceFrame(page)
        layout.addWidget(self.frame, 1)

        size_row = QHBoxLayout()
        size_row.addStretch()
        small = QLabel("A", objectName="meta")
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(80, 160)
        self.size_slider.setSingleStep(10)
        self.size_slider.setPageStep(20)
        self.size_slider.setFixedWidth(110)
        self.size_slider.setAccessibleName("Text size")
        self.size_slider.setToolTip("Text size, as a reader might set it")
        self.size_slider.valueChanged.connect(self.text_size_changed.emit)
        big = QLabel("A", objectName="meta")
        f = big.font()
        f.setPointSizeF(f.pointSizeF() + 4)
        big.setFont(f)
        size_row.addWidget(small)
        size_row.addWidget(self.size_slider)
        size_row.addWidget(big)
        size_row.addStretch()
        layout.addLayout(size_row)
        self.caption = QLabel(objectName="meta")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.caption)
        note = QLabel("Readers can change the size and the font.", objectName="meta")
        note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(note)

    def _device(self, key: str) -> None:
        self.frame.set_device(key)
        self.device_changed.emit(key)

    def set_device(self, key: str) -> None:
        self.devices.set_current(key if key in DEVICES else DEFAULT_DEVICE)
        self.frame.set_device(key)

    def set_text_size(self, percent: int) -> None:
        self.size_slider.blockSignals(True)
        self.size_slider.setValue(max(80, min(160, percent)))
        self.size_slider.blockSignals(False)


# ---- Style and font cards ---------------------------------------------------------------------

SAMPLE = (
    "The stairs turned eleven times before they reached the glass. Ada counted them every "
    "night, the way her father had."
)
SAMPLE_2 = "She lit the lamp at 17:42, exactly, and wrote it down."
# Sample text size in pixels: near reading size, so the styles can be told apart at a glance.
SAMPLE_PX = 14.0


class ChoiceCard(QAbstractButton):
    """A card that shows a choice instead of naming it. Gold edge when chosen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def _frame(self, p: QPainter) -> QRectF:
        c = theme.colors()
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(c.card))
        if self.isChecked():
            pen = p.pen()
            pen.setColor(QColor(c.accent))
            pen.setWidthF(2)
            p.setPen(pen)
        else:
            hover = self.underMouse()
            p.setPen(theme.mix(c.hair, c.ink, 0.3 if hover else 0.0))
        p.drawRoundedRect(r, 10, 10)
        if self.hasFocus():
            pen = p.pen()
            pen.setColor(theme.qc(c.accent, 0.6))
            pen.setWidthF(1)
            pen.setStyle(Qt.PenStyle.DotLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 8, 8)
        return r


def _whole_lines(doc: QTextDocument, height: float) -> float:
    """The height of the lines of doc that fit whole in height, so no line shows cut in half."""
    layout = doc.documentLayout()
    bottom = 0.0
    block = doc.begin()
    while block.isValid():
        top = layout.blockBoundingRect(block).top()
        text_layout = block.layout()
        for i in range(text_layout.lineCount()):
            line = text_layout.lineAt(i).rect()
            end = top + line.bottom()
            if end > height:
                return bottom
            bottom = end
        block = block.next()
    return height


class StyleCard(ChoiceCard):
    """A reading style shown as a few lines set in it."""

    def __init__(self, style: Style, parent=None):
        super().__init__(parent)
        self.style_ = style
        self.family = "serif"
        self.setAccessibleName(f"{style.name} reading style")
        self.setToolTip(style.summary)
        self.setMinimumSize(200, 176)

    def sizeHint(self):
        return QSize(240, 180)

    def paintEvent(self, _event):
        c = theme.colors()
        p = QPainter(self)
        r = self._frame(p)
        inner = r.adjusted(14, 12, -14, -10)
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        family = self.family if self.style_.family == "serif" else theme.sans_family()
        doc.setDefaultStyleSheet(
            preview_css(self.style_.key, family, SAMPLE_PX, theme.line_spacing(family))
            + f"body {{ color: {c.ink2}; }}"
        )
        doc.setHtml(f"<html><body><p class='first'>{SAMPLE}</p><p>{SAMPLE_2}</p></body></html>")
        doc.setTextWidth(inner.width())
        p.save()
        p.translate(inner.topLeft())
        clip = QRectF(0, 0, inner.width(), _whole_lines(doc, inner.height() - 24))
        p.setClipRect(clip)
        doc.drawContents(p, clip)
        p.restore()
        name_font = QFont(self.font())
        name_font.setWeight(QFont.Weight.Medium)
        p.setFont(name_font)
        p.setPen(QColor(c.ink))
        fm = QFontMetricsF(name_font)
        base = QPointF(inner.left(), inner.bottom() - 2)
        p.drawText(base, self.style_.name)
        p.setFont(self.font())
        p.setPen(QColor(c.muted))
        p.drawText(
            base + QPointF(fm.horizontalAdvance(self.style_.name) + 8, 0), self.style_.summary
        )


class FontCard(ChoiceCard):
    """A font shown by its own letters."""

    def __init__(self, key: str, name: str, summary: str, family: str, parent=None):
        super().__init__(parent)
        self.key, self.name, self.family = key, name, family
        self.setAccessibleName(f"{name} font")
        self.setToolTip(summary)
        self.setMinimumSize(110, 78)

    def sizeHint(self):
        return QSize(130, 80)

    def paintEvent(self, _event):
        c = theme.colors()
        p = QPainter(self)
        r = self._frame(p)
        sample = QFont(self.family)
        sample.setPixelSize(26)
        p.setFont(sample)
        p.setPen(QColor(c.ink))
        p.drawText(
            QRectF(r.left() + 12, r.top() + 6, r.width() - 24, 36),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "Ag",
        )
        p.setFont(self.font())
        fm = QFontMetricsF(self.font())
        p.setPen(QColor(c.ink if self.isChecked() else c.ink2))
        p.drawText(
            QRectF(r.left() + 12, r.bottom() - 26, r.width() - 24, 18),
            Qt.AlignmentFlag.AlignLeft,
            fm.elidedText(self.name, Qt.TextElideMode.ElideRight, r.width() - 24),
        )


# ---- The book by chapter length ---------------------------------------------------------------


class LengthBar(QWidget):
    """Every chapter as a segment as long as its word count. Select one to open it."""

    chapter_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(26)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Chapters by length")
        self.chapters: list[tuple[str, str, int]] = []  # id, title, words
        self.current: str | None = None
        self._rects: list[tuple[QRectF, str, str, int]] = []

    def set_chapters(self, chapters: list[tuple[str, str, int]], current: str | None) -> None:
        self.chapters, self.current = chapters, current
        self.update()

    def sizeHint(self):
        return QSize(400, 26)

    def paintEvent(self, _event):
        c = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 2, 0, -2)
        self._rects = []
        if not self.chapters:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c.line))
            p.drawRoundedRect(r, 5, 5)
            return
        gap = 2.0
        total = sum(max(1, w) for _i, _t, w in self.chapters)
        usable = r.width() - gap * (len(self.chapters) - 1)
        clip = QPainterPath()
        clip.addRoundedRect(r, 5, 5)
        p.setClipPath(clip)
        x = r.left()
        small = QFont(self.font())
        small.setPixelSize(11)
        p.setFont(small)
        fm = QFontMetricsF(small)
        for n, (cid, title, words) in enumerate(self.chapters, 1):
            w = max(3.0, usable * max(1, words) / total)
            seg = QRectF(x, r.top(), w, r.height())
            on = cid == self.current
            p.fillRect(seg, QColor(c.accent if on else c.line))
            label = f"{n} {title}"
            room = w - 12
            if room > fm.horizontalAdvance(f"{n}"):
                p.setPen(QColor("#2a2010" if on else c.ink2))
                p.drawText(
                    seg.adjusted(6, 0, -6, 0),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    fm.elidedText(label, Qt.TextElideMode.ElideRight, room)
                    if room > fm.horizontalAdvance(label[:4] + "…")
                    else f"{n}",
                )
            self._rects.append((seg, cid, title, words))
            x += w + gap

    def _at(self, pos) -> tuple[QRectF, str, str, int] | None:
        for item in self._rects:
            if item[0].adjusted(-1, -4, 1, 4).contains(QPointF(pos)):
                return item
        return None

    def mouseMoveEvent(self, event):
        hit = self._at(event.position())
        if hit:
            n = [r[1] for r in self._rects].index(hit[1]) + 1
            self.setToolTip(f"{n} · {hit[2] or 'Untitled chapter'} · {hit[3]:,} words")
        else:
            self.setToolTip("")

    def mousePressEvent(self, event):
        hit = self._at(event.position())
        if hit and event.button() == Qt.MouseButton.LeftButton:
            self.chapter_clicked.emit(hit[1])


def status_dot(color: str, size: int = 8) -> QLabel:
    dot = QLabel()
    dot.setFixedSize(size, size)
    dot.setStyleSheet(f"background: {color}; border-radius: {size // 2}px;")
    return dot
