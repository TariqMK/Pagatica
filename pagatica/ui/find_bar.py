"""Find and replace: the bar over the editor, and what its buttons do in the window."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QUndoCommand
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
)

from ..find import Query, matches, replaced
from ..formatting import Edit
from . import theme
from .cards import Segmented

log = logging.getLogger(__name__)
MAX_MARKED = 2000


class FindBar(QFrame):
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("findBar")
        grid = QGridLayout(self)
        grid.setContentsMargins(16, 10, 16, 10)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(8)
        self.text = QLineEdit(placeholderText="Find")
        self.text.setAccessibleName("Find")
        self.new = QLineEdit(placeholderText="Replace with")
        self.new.setAccessibleName("Replace with")
        self.previous = QPushButton("Previous", objectName="small")
        self.next = QPushButton("Next", objectName="small")
        self.replace = QPushButton("Replace", objectName="small")
        self.replace_all = QPushButton("Replace All", objectName="small")
        self.done = QPushButton("Done", objectName="small")
        for col, w in enumerate((self.text, self.previous, self.next, self.done)):
            grid.addWidget(w, 0, col)
        for col, w in enumerate((self.new, self.replace, self.replace_all)):
            grid.addWidget(w, 1, col)
        grid.setColumnStretch(0, 1)

        self.scope = Segmented([("chapter", "This chapter"), ("book", "Whole book")], "pill")
        self.scope.set_current("chapter")
        self.scope.setToolTip("Searches the text. Titles and picture addresses are left alone.")
        self.case = QCheckBox("Match case")
        self.words = QCheckBox("Whole words")
        self.count = QLabel(objectName="meta")
        options = QHBoxLayout()
        options.setSpacing(12)
        options.addWidget(self.scope)
        options.addWidget(self.case)
        options.addWidget(self.words)
        options.addStretch()
        options.addWidget(self.count)
        grid.addLayout(options, 2, 0, 1, 4)
        self.done.clicked.connect(self.closed)

    def whole_book(self) -> bool:
        return self.scope.buttons["book"].isChecked()

    def query(self) -> Query:
        return Query(self.text.text(), self.case.isChecked(), self.words.isChecked())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.closed.emit()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.new.hasFocus():
                self.replace.click()
            elif event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.previous.click()
            else:
                self.next.click()
        else:
            super().keyPressEvent(event)


class ReplaceInBook(QUndoCommand):
    """A replacement in several chapters. Undo leaves out any chapter edited since."""

    def __init__(self, finder: Finder, changes: list[tuple]):
        super().__init__("Replace All")
        self.finder, self.changes = finder, changes

    def redo(self):
        self.finder.set_texts([(ch, old, new) for ch, old, new in self.changes])

    def undo(self):
        self.finder.set_texts([(ch, new, old) for ch, old, new in self.changes])


class Finder(QObject):
    def __init__(self, window, bar: FindBar):
        super().__init__(window)
        self.window, self.bar = window, bar
        self.spans: list[tuple[int, int]] = []
        self.timer = QTimer(self, singleShot=True, interval=150)
        self.timer.timeout.connect(self.refresh)
        bar.text.textChanged.connect(self.timer.start)
        bar.case.toggled.connect(self.refresh)
        bar.words.toggled.connect(self.refresh)
        bar.scope.changed.connect(lambda _k: self.refresh())
        bar.next.clicked.connect(lambda: self.step(1))
        bar.previous.clicked.connect(lambda: self.step(-1))
        bar.replace.clicked.connect(self.replace_one)
        bar.replace_all.clicked.connect(self.replace_all)
        bar.closed.connect(self.close)

    def is_open(self) -> bool:
        return not self.bar.isHidden()

    def open(self):
        w = self.window
        if not w.book.chapters:
            return
        w.set_stage("write")
        text, start, end = w._selection()
        chosen = text[start:end]
        if chosen and "\n" not in chosen:
            self.bar.text.setText(chosen)
        self.bar.show()
        self.bar.text.setFocus()
        self.bar.text.selectAll()
        self.refresh()

    def close(self):
        self.bar.hide()
        self.timer.stop()
        self.spans = []
        self.window.editor.setExtraSelections([])
        self.window.editor.setFocus()

    def changed(self):
        """The text or the open chapter changed."""
        if self.is_open():
            self.timer.start()

    def _chapter(self):
        return self.window.chapter(self.window.current_id)

    def refresh(self):
        self.timer.stop()
        ch = self._chapter()
        if not self.is_open() or ch is None:
            return
        query = self.bar.query()
        self.spans = matches(ch, query)
        self._mark(ch.text)
        here = len(self.spans)
        chapters = [c for c in self.window.book.chapters if c is not ch]
        total = here + sum(len(matches(c, query)) for c in chapters) if query.text else 0
        if not query.text:
            text = ""
        elif self.bar.whole_book():
            text = f"{here:,} here · {total:,} in the book"
        else:
            text = f"{self._position()}{here:,} in this chapter"
        self.bar.count.setText(text)
        n = total if self.bar.whole_book() else here
        for b in (self.bar.next, self.bar.previous, self.bar.replace, self.bar.replace_all):
            b.setEnabled(n > 0)

    def _position(self) -> str:
        _text, start, end = self.window._selection()
        return f"{self.spans.index((start, end)) + 1} of " if (start, end) in self.spans else ""

    def _mark(self, text: str):
        editor = self.window.editor
        fmt = QTextCharFormat()
        colour = QColor(theme.colors().accent)
        colour.setAlphaF(0.35)
        fmt.setBackground(colour)
        marks = []
        place = _qt_positions(text)
        for a, b in self.spans[:MAX_MARKED]:
            s = QTextEdit.ExtraSelection()
            s.format = fmt
            s.cursor = editor.textCursor()
            s.cursor.setPosition(place(a))
            s.cursor.setPosition(place(b), s.cursor.MoveMode.KeepAnchor)
            marks.append(s)
        editor.setExtraSelections(marks)

    def _select(self, span: tuple[int, int]):
        editor = self.window.editor
        place = _qt_positions(self._chapter().text)
        cur = editor.textCursor()
        cur.setPosition(place(span[0]))
        cur.setPosition(place(span[1]), cur.MoveMode.KeepAnchor)
        editor.setTextCursor(cur)
        editor.ensureCursorVisible()

    def step(self, way: int):
        self.refresh()
        _text, start, end = self.window._selection()
        if way > 0:
            ahead = [s for s in self.spans if s[0] >= end and s != (start, end)]
        else:
            ahead = [s for s in reversed(self.spans) if s[1] <= start and s != (start, end)]
        if ahead:
            self._select(ahead[0])
        elif self.bar.whole_book() and self._step_chapter(way):
            pass
        elif self.spans:  # Round again from the other end
            self._select(self.spans[0 if way > 0 else -1])
        self.refresh()

    def _step_chapter(self, way: int) -> bool:
        chapters, at = self.window.book.chapters, self.window.current_index()
        query = self.bar.query()
        for i in range(1, len(chapters)):
            ch = chapters[(at + way * i) % len(chapters)]
            found = matches(ch, query)
            if found:
                self.window.select_chapter(ch.id)
                self.spans = found
                self._select(found[0 if way > 0 else -1])
                return True
        return False

    def replace_one(self):
        self.refresh()
        text, start, end = self.window._selection()
        if (start, end) in self.spans:
            new = self.bar.new.text()
            at = start + len(new)
            edit = Edit(text[:start] + new + text[end:], at, at)
            self.window._apply_edit(text, edit, focus=False)
        self.step(1)

    def replace_all(self):
        query, new = self.bar.query(), self.bar.new.text()
        if not self.bar.whole_book():
            ch = self._chapter()
            text, n = replaced(ch, query, new)
            if n:
                pos = min(self.window._selection()[1], len(text))
                self.window._apply_edit(ch.text, Edit(text, pos, pos), focus=False)
            self.refresh()
            self.bar.count.setText(f"Replaced {n:,}")
            return
        changes, total = [], 0
        for ch in self.window.book.chapters:
            text, n = replaced(ch, query, new)
            if n:
                changes.append((ch, ch.text, text))
                total += n
        if not changes or not self._confirm(query.text, new, total, len(changes)):
            return
        self.window.undo_stack.push(ReplaceInBook(self, changes))
        log.info("Replaced %d matches in %d chapters", total, len(changes))
        self.refresh()
        self.bar.count.setText(f"Replaced {total:,}")

    def _confirm(self, old: str, new: str, total: int, chapters: int) -> bool:
        box = QMessageBox(self.window)
        box.setWindowTitle("Replace All")
        what = f"with “{new}”" if new else "with nothing"
        box.setText(f"Replace “{old}” {what} in the whole book?")
        box.setInformativeText(
            f"{total:,} match{'es' if total != 1 else ''} in {chapters} chapter"
            f"{'s' if chapters != 1 else ''}. Edit > Undo Replace All puts them back."
        )
        yes = box.addButton("Replace All", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is yes

    def set_texts(self, changes: list[tuple]):
        """Puts new texts in chapters that still hold the text this change was made from."""
        skipped = []
        for ch, old, new in changes:
            if ch.text == new:
                continue
            if ch.text != old:
                skipped.append(ch.title or "Untitled chapter")
            else:
                ch.text = new
                if ch.id == self.window.current_id:
                    # Loads it afresh, so the editor's own undo can't take back this chapter only
                    self.window.open_chapter(ch.id)
        self.window.set_dirty()
        self.window.refresh_cards()
        self.window.refresh_counts()
        self.window.refresh_preview()
        self.changed()
        if skipped:
            self.window.say("Left alone, edited since: " + ", ".join(skipped[:5]))


def _qt_positions(text: str):
    """Turns Python positions into Qt's, which count characters such as emoji twice."""
    if text.isascii() or max(text, default="") < "\U00010000":
        return lambda i: i
    wide = [i for i, c in enumerate(text) if c > "\uffff"]
    from bisect import bisect_left

    return lambda i: i + bisect_left(wide, i)
