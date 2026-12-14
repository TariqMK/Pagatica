"""Pagatica's own widgets: the bound-book cover, chapter rows, the editor and the page preview."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QImageReader,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QFrame,
    QPlainTextEdit,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTextBrowser,
    QWidget,
)

from . import theme

CHAPTER_ID = Qt.ItemDataRole.UserRole
CHAPTER_WORDS = Qt.ItemDataRole.UserRole + 1


class CoverView(QWidget):
    """The book drawn as a bound volume: the cover picture (or set type) with a spine edge."""

    clicked = Signal()

    def __init__(self, width: int, height: int, parent=None, clickable: bool = False):
        super().__init__(parent)
        self.setFixedSize(width + 4, height + 6)  # Room for the shadow
        self._book_size = QSize(width, height)
        self._pixmap: QPixmap | None = None
        self._title = ""
        self._author = ""
        self._clickable = clickable
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_book(self, title: str, author: str, cover: Path | None) -> None:
        self._title, self._author = title, author
        self._pixmap = None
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
        book = QRectF(1, 1, w, h)
        path = QPainterPath()
        path.addRoundedRect(book, 3, 3)

        # Soft neutral shadow under the book
        shadow = QColor(0, 0, 0, 40 if not theme.is_dark() else 90)
        for i, alpha in ((3, 0.35), (2, 0.6), (1, 1.0)):
            c = QColor(shadow)
            c.setAlphaF(shadow.alphaF() * alpha)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(book.translated(i * 0.6, i), 3, 3)

        p.save()
        p.setClipPath(path)
        if self._pixmap:
            pm = self._pixmap
            scale = max(w / pm.width(), h / pm.height())
            sw, sh = pm.width() * scale, pm.height() * scale
            p.drawPixmap(QRectF(1 + (w - sw) / 2, 1 + (h - sh) / 2, sw, sh), pm, QRectF(pm.rect()))
        else:
            self._paint_typeset(p, book)
        # Spine: a darker band with a thin highlight where the cover hinges.
        spine = max(3.0, w * 0.06)
        p.fillRect(QRectF(1, 1, spine, h), QColor(0, 0, 0, 46))
        p.fillRect(QRectF(1 + spine, 1, 1, h), QColor(255, 255, 255, 60))
        p.restore()
        edge = QColor(0, 0, 0, 40)
        p.setPen(edge)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def _paint_typeset(self, p: QPainter, book: QRectF) -> None:
        """No cover picture: a plain cloth cover with the title set in serif."""
        cloth = QColor("#e9e4da") if not theme.is_dark() else QColor("#3a3833")
        ink = QColor("#2b2722") if not theme.is_dark() else QColor("#e9e4da")
        p.fillRect(book, cloth)
        w = book.width()
        inner = book.adjusted(w * 0.14, book.height() * 0.16, -w * 0.08, -book.height() * 0.1)
        title_font = QFont(theme.serif_family())
        title_font.setPixelSize(max(7, round(w * 0.13)))
        p.setFont(title_font)
        p.setPen(ink)
        title = self._title or "Untitled book"
        flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
        used = p.boundingRect(inner, flags, title)
        p.drawText(inner, flags, title)
        rule_y = used.bottom() + w * 0.08
        p.fillRect(QRectF(book.center().x() - w * 0.1, rule_y, w * 0.2, 1), ink)
        if self._author:
            author_font = QFont(theme.serif_family())
            author_font.setPixelSize(max(6, round(w * 0.08)))
            p.setFont(author_font)
            p.drawText(
                QRectF(inner.left(), rule_y + w * 0.06, inner.width(), inner.bottom() - rule_y),
                flags,
                self._author,
            )


class ChapterDelegate(QStyledItemDelegate):
    """A chapter row: number in a fixed column, title, and the word count right-aligned."""

    ROW_HEIGHT = 32

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.ROW_HEIGHT)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        title, opt.text = opt.text, ""
        style = opt.widget.style() if opt.widget else None
        if style:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, p, opt.widget)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        active = bool(opt.state & QStyle.StateFlag.State_Active)
        group = QPalette.ColorGroup.Active if active else QPalette.ColorGroup.Inactive
        if selected:
            main = opt.palette.color(group, QPalette.ColorRole.HighlightedText)
            muted = QColor(main)
            muted.setAlphaF(0.75)
        else:
            main = opt.palette.color(group, QPalette.ColorRole.Text)
            muted = theme.secondary_text()
        r = opt.rect.adjusted(8, 0, -10, 0)
        mono = theme.mono_font()
        mono.setPointSizeF(max(9.0, opt.font.pointSizeF() - 2))
        p.save()
        p.setFont(mono)
        p.setPen(muted)
        number_w = 24
        p.drawText(
            QRect(r.left(), r.top(), number_w, r.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"{index.row() + 1}",
        )
        words = index.data(CHAPTER_WORDS) or 0
        words_text = f"{words:,}"
        words_w = p.fontMetrics().horizontalAdvance(words_text)
        p.drawText(
            QRect(r.right() - words_w, r.top(), words_w, r.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            words_text,
        )
        p.setFont(opt.font)
        p.setPen(main)
        title_rect = QRect(
            r.left() + number_w, r.top(), r.width() - number_w - words_w - 12, r.height()
        )
        elided = p.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, title_rect.width())
        p.drawText(title_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elided)
        p.restore()


class MarkdownHighlighter(QSyntaxHighlighter):
    """Quiet Markdown hints: headings weigh more, markup characters fade back."""

    _heading = re.compile(r"^(#{1,6})\s.*$")
    _emphasis = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1|(\*|_)(?=\S)(.+?)(?<=\S)\3")
    _link = re.compile(r"!?\[[^\]]*\]\([^)]*\)")
    _quote = re.compile(r"^>\s?")

    def __init__(self, document, enabled: bool = True):
        super().__init__(document)
        self.enabled = enabled

    def highlightBlock(self, text: str):
        if not self.enabled:
            return
        muted = QTextCharFormat()
        muted.setForeground(theme.markup_color())
        m = self._heading.match(text)
        if m:
            heading = QTextCharFormat()
            heading.setFontWeight(QFont.Weight.DemiBold)
            self.setFormat(0, len(text), heading)
            muted_heading = QTextCharFormat(heading)
            muted_heading.setForeground(theme.secondary_text())
            self.setFormat(0, len(m.group(1)), muted_heading)
            return
        q = self._quote.match(text)
        if q:
            self.setFormat(0, q.end(), muted)
        for m in self._emphasis.finditer(text):
            strong = m.group(1) is not None
            marker = len(m.group(1) or m.group(3))
            fmt = QTextCharFormat()
            if strong:
                fmt.setFontWeight(QFont.Weight.DemiBold)
            else:
                fmt.setFontItalic(True)
            self.setFormat(m.start(), m.end() - m.start(), fmt)
            self.setFormat(m.start(), marker, muted)
            self.setFormat(m.end() - marker, marker, muted)
        for m in self._link.finditer(text):
            self.setFormat(m.start(), m.end() - m.start(), muted)


class ChapterEditor(QPlainTextEdit):
    """The writing surface: a centred column about 70 characters wide."""

    MAX_COLUMN = 720
    column_changed = Signal(int)  # Side margin in pixels, so the title can line up

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(True)
        font = theme.ui_font(delta=1)
        self.setFont(font)
        self.document().setDocumentMargin(4)
        self.setPlaceholderText(
            "Write here. Use # for a heading, *italic*, **bold**, and * * * for a scene break."
        )

    def resizeEvent(self, event):
        side = max(24, (self.width() - self.MAX_COLUMN) // 2)
        self.setViewportMargins(side, 20, side, 20)
        self.column_changed.emit(side)
        super().resizeEvent(event)


class PageView(QTextBrowser):
    """The preview page. Pictures are scaled down to the page width."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setOpenLinks(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(32)

    def loadResource(self, kind, url: QUrl):
        if kind == int(QTextDocument.ResourceType.ImageResource) and url.isLocalFile():
            image = QImage(url.toLocalFile())
            if not image.isNull():
                limit = max(80, int(self.viewport().width() - 2 * self.document().documentMargin()))
                if image.width() > limit:
                    ratio = self.devicePixelRatioF()
                    image = image.scaledToWidth(
                        int(limit * ratio), Qt.TransformationMode.SmoothTransformation
                    )
                    image.setDevicePixelRatio(ratio)
                return image
        return super().loadResource(kind, url)
