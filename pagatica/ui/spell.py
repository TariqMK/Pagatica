"""Spell check in the editor: loads the book's dictionary, marks words, offers corrections."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QTextCursor

from .. import spelling
from .widgets import _units
from .workers import Worker, start

log = logging.getLogger(__name__)
_loaded: dict[tuple[str, ...], spelling.Speller] = {}


class LoadSpeller(Worker):
    def __init__(self, names: tuple[str, ...]):
        super().__init__()
        self.names = names

    def work(self):
        return spelling.Speller(self.names)


class SpellCheck(QObject):
    def __init__(self, window, data_dir):
        super().__init__(window)
        self.window = window
        self.personal = spelling.PersonalWords(data_dir)
        self.speller: spelling.Speller | None = None
        self.names: tuple[str, ...] = ()
        self._loading: tuple[str, ...] | None = None
        self.timer = QTimer(self, singleShot=True, interval=400)
        self.timer.timeout.connect(self.refresh)
        window.editor.menu_opening.connect(self.fill_menu)

    def refresh(self):
        """Follows the book's language and the menu setting. Does nothing until the window is
        on screen, so starting stays fast."""
        w = self.window
        if not getattr(w, "_shown", False):
            return
        self.names = spelling.codes_for(w.book.language)
        if not w.settings.check_spelling or not self.names:
            self._use(None)
        elif self.names in _loaded:
            self._use(_loaded[self.names])
        elif self._loading != self.names:
            self._use(None)
            self._loading = self.names
            worker = LoadSpeller(self.names)
            worker.finished.connect(self.on_loaded)
            worker.failed.connect(self.on_failed)
            self._worker = worker
            w._threads.append(start(worker, w))
        w.refresh_spelling_label()

    def on_loaded(self, speller):
        self._loading = None
        _loaded[speller.names] = speller
        log.info("Spelling dictionary loaded: %s", ", ".join(speller.names))
        self.refresh()

    def on_failed(self, message: str):
        self._loading = None
        log.warning("Spelling dictionary not loaded: %s", message)

    def _use(self, speller):
        if speller is self.speller:
            return
        self.speller = speller
        self.window.highlighter.right = self.right if speller else None
        self.window.highlighter.rehighlight()

    def right(self, word: str) -> bool:
        return word in self.personal or self.speller.right(word)

    def fill_menu(self, menu, cursor: QTextCursor):
        """Puts corrections at the top of the editor's right-click menu."""
        if not self.speller:
            return
        block = cursor.block()
        text, at = block.text(), cursor.positionInBlock()
        marked = spelling.mistakes(text, self.right, self.window.highlighter.enabled)
        for a, b in marked:
            span = _units(text[:a]), _units(text[:b])  # Where the word is for Qt
            if span[0] <= at <= span[1]:
                word = text[a:b]
                break
        else:
            return
        first = menu.actions()[0] if menu.actions() else None
        start_of_block = block.position()
        actions = []
        for s in self.speller.suggest(word):
            act = menu.addAction(s)
            act.triggered.connect(
                lambda _c=False, new=s, b=start_of_block: self.correct(b, span, word, new)
            )
            actions.append(act)
        if not actions:
            none = menu.addAction("No suggestions")
            none.setEnabled(False)
            actions.append(none)
        actions.append(menu.addSeparator())
        add = menu.addAction("Add to Dictionary")
        add.triggered.connect(lambda: self.accept(word, keep=True))
        ignore = menu.addAction("Ignore Until Pagatica Closes")
        ignore.triggered.connect(lambda: self.accept(word, keep=False))
        actions += [add, ignore, menu.addSeparator()]
        for act in actions:
            menu.removeAction(act)
            menu.insertAction(first, act)

    def correct(self, block: int, span: tuple[int, int], word: str, new: str):
        cur = self.window.editor.textCursor()
        cur.setPosition(block + span[0])
        cur.setPosition(block + span[1], cur.MoveMode.KeepAnchor)
        if cur.selectedText() == word:
            cur.insertText(new)
            self.window.editor.setTextCursor(cur)

    def accept(self, word: str, keep: bool):
        if not keep:
            self.personal.ignore(word)
        elif not self.personal.add(word):
            self.window.say("The word couldn't be saved. It counts until Pagatica closes.")
        self.window.highlighter.rehighlight()
