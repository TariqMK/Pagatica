"""Find and replace, spell check, pages and recovery, used through the window."""

import time

import pytest
from PySide6.QtGui import QTextCharFormat
from PySide6.QtWidgets import QMenu, QMessageBox

from pagatica import packs
from pagatica.book import Book, Chapter
from pagatica.recovery import Recovery
from pagatica.settings import Settings, SettingsStore
from pagatica.ui.main_window import CHAPTER_NUMBER, MainWindow

needs_packs = pytest.mark.skipif(
    not packs.available("spelling", "en_GB.zip"), reason="run scripts/bundle_tools.py first"
)


def load(window, *texts):
    window.load_book(
        Book(title="T", chapters=[Chapter(f"C{i}", t) for i, t in enumerate(texts)]), None
    )
    window.select_chapter(window.book.chapters[0].id)


def texts(window):
    return [c.text for c in window.book.chapters]


def find(window, text, new="", book=False):
    window.finder.open()
    bar = window.find_bar
    bar.scope.set_current("book" if book else "chapter")
    bar.text.setText(text)
    bar.new.setText(new)
    window.finder.refresh()
    return bar


def test_find_steps_and_wraps(window):
    load(window, "😀 cat and cat")
    bar = find(window, "cat")
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.Start)
    picked = []
    for _ in range(3):
        bar.next.click()
        picked.append(window._selection()[1:])
    assert picked == [(2, 5), (10, 13), (2, 5)]
    assert window.editor.textCursor().selectedText() == "cat"
    assert len(window.editor.extraSelections()) == 2


def test_find_goes_on_to_the_next_chapter(window):
    load(window, "cat", "dog", "a cat")
    bar = find(window, "cat", book=True)
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.End)
    bar.next.click()
    assert window.current_id == window.book.chapters[2].id
    assert window.editor.textCursor().selectedText() == "cat"


def test_replace_one_then_all_and_undo(window):
    load(window, "cat cat cat", "cat")
    bar = find(window, "cat", "dog")
    window.editor.moveCursor(window.editor.textCursor().MoveOperation.Start)
    bar.next.click()
    bar.replace.click()
    assert texts(window) == ["dog cat cat", "cat"]
    bar.replace_all.click()
    assert texts(window) == ["dog dog dog", "cat"]
    window.editor.undo()
    assert texts(window)[0] == "dog cat cat"


def test_replace_in_the_book_asks_and_undoes_as_one(window, monkeypatch):
    load(window, "cat one", "two", "three cat cat")
    before = texts(window)
    bar = find(window, "cat", "dog", book=True)
    asked = []
    monkeypatch.setattr(window.finder, "_confirm", lambda *a: asked.append(a) or False)
    bar.replace_all.click()
    assert texts(window) == before and asked == [("cat", "dog", 3, 2)]
    monkeypatch.setattr(window.finder, "_confirm", lambda *a: True)
    bar.replace_all.click()
    assert texts(window) == ["dog one", "two", "three dog dog"]
    assert window.editor.toPlainText() == "dog one"
    assert not window.editor.document().isUndoAvailable()
    window.undo_stack.undo()
    assert texts(window) == before and window.editor.toPlainText() == "cat one"
    window.undo_stack.redo()
    assert texts(window) == ["dog one", "two", "three dog dog"]


def test_undo_of_a_book_replace_keeps_later_typing(window, monkeypatch):
    load(window, "cat", "cat")
    bar = find(window, "cat", "dog", book=True)
    monkeypatch.setattr(window.finder, "_confirm", lambda *a: True)
    bar.replace_all.click()
    window.book.chapters[1].text += " and more"
    while window.undo_stack.canUndo():
        window.undo_stack.undo()
    assert texts(window) == ["cat", "dog and more"]


def test_pages_are_added_once_and_not_numbered(window):
    load(window, "one", "two")
    window.add_page("dedication")
    window.add_page("title")
    window.add_page("dedication")
    assert [c.kind for c in window.book.chapters] == ["title", "dedication", "", ""]
    assert window.current_id == window.book.chapters[1].id
    numbers = [window.chapter_list.item(i).data(CHAPTER_NUMBER) for i in range(4)]
    assert numbers == ["", "", "1", "2"]
    window.undo_stack.undo()
    window.undo_stack.undo()
    assert texts(window) == ["one", "two"]


def wait(qapp, until, seconds=10):
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    assert until()


def underlined(window):
    block = window.editor.document().firstBlock()
    wave = QTextCharFormat.UnderlineStyle.SpellCheckUnderline
    return [
        block.text()[f.start : f.start + f.length]
        for f in block.layout().formats()
        if f.format.underlineStyle() == wave
    ]


@needs_packs
def test_spelling_is_marked_corrected_and_learned(window, qapp):
    window.show()
    load(window, "The harbuor was **quiiet** today")
    window.book.language = "en-GB"
    window.spell.refresh()
    wait(qapp, lambda: window.spell.speller)
    assert "".join(underlined(window)) == "harbuorquiiet"
    cur = window.editor.textCursor()
    cur.setPosition(6)
    menu = QMenu()
    window.spell.fill_menu(menu, cur)
    names = [a.text() for a in menu.actions()]
    assert "harbour" in names and "Add to Dictionary" in names
    next(a for a in menu.actions() if a.text() == "harbour").trigger()
    assert window.book.chapters[0].text.startswith("The harbour was")
    window.spell.accept("quiiet", keep=False)
    assert underlined(window) == []


@needs_packs
@pytest.mark.parametrize("at", [8, 12, 15])  # Its start, middle and end; each emoji is two
def test_a_word_after_emoji_is_corrected(window, qapp, at):
    window.show()
    load(window, "First 😀\n\n😀 😀 a harbuor, quiiet 😀")
    window.book.language = "en-GB"
    window.spell.refresh()
    wait(qapp, lambda: window.spell.speller)
    cur = window.editor.textCursor()
    cur.setPosition(window.editor.document().findBlockByNumber(2).position() + at)
    menu = QMenu()
    window.spell.fill_menu(menu, cur)
    names = [a.text() for a in menu.actions()]
    assert "harbour" in names
    next(a for a in menu.actions() if a.text() == "harbour").trigger()
    assert window.book.chapters[0].text == "First 😀\n\n😀 😀 a harbour, quiiet 😀"


@needs_packs
def test_spelling_follows_the_language_and_the_setting(window, qapp):
    window.show()
    load(window, "The harbuor")
    window.book.language = "en-GB"
    window.spell.refresh()
    wait(qapp, lambda: window.spell.speller)
    window.spelling_action.trigger()
    assert not window.settings.check_spelling and underlined(window) == []
    window.spelling_action.trigger()
    assert underlined(window) == ["harbuor"]
    window.book.language = "ur"
    window.spell.refresh()
    assert underlined(window) == []
    assert "No spelling dictionary" in window.spelling_label.text()


@pytest.fixture
def make_window(qapp, tmp_path):
    made = []

    def make():
        w = MainWindow(SettingsStore(tmp_path), Settings())
        made.append(w)
        return w

    yield make
    for w in made:
        w.setWindowModified(False)
        w.close()
        w.deleteLater()
    qapp.processEvents()


def answer(monkeypatch, name):
    def run(box):
        box.show()
        next(b for b in box.buttons() if b.text() == name).click()

    monkeypatch.setattr(QMessageBox, "exec", run)


def crash(window):
    """Leaves the recovery copy behind, unlocked, as when the process dies."""
    window.write_recovery()
    path = window.recovery.path
    window.recovery._held.unlock()
    window.recovery.path = window.recovery._held = None
    return path


def test_recover_after_a_crash(make_window, monkeypatch, tmp_path):
    first = make_window()
    load(first, "words")
    first.editor.setPlainText("words nobody saved")
    assert first.recovery_timer.isActive()
    path = crash(first)
    second = make_window()
    answer(monkeypatch, "Recover")
    second.offer_recovery()
    assert texts(second) == ["words nobody saved"]
    assert second.isWindowModified() and not path.exists()
    assert len(list((tmp_path / "recovery").glob("*.json"))) == 1


def test_ask_me_later_keeps_the_copy(make_window, monkeypatch, tmp_path):
    first = make_window()
    load(first, "words")
    first.editor.setPlainText("more")
    path = crash(first)
    second = make_window()
    answer(monkeypatch, "Ask Me Later")
    second.offer_recovery()
    assert path.exists() and len(Recovery(tmp_path).find()) == 1


def test_saving_clears_the_copy(make_window, tmp_path):
    w = make_window()
    load(w, "words")
    w.editor.setPlainText("more")
    w.write_recovery()
    assert w.recovery.path.exists()
    w.project_path = tmp_path / "b.pagatica"
    assert w.save()
    assert w.recovery.path is None and not list((tmp_path / "recovery").glob("*"))


@needs_packs
def test_marking_spelling_is_not_an_edit(window, qapp):
    window.show()
    load(window, "The harbuor")
    window.book.language = "en-GB"
    window.spell.refresh()
    wait(qapp, lambda: window.spell.speller)
    qapp.processEvents()
    assert underlined(window) == ["harbuor"]
    window.spell.accept("harbuor", keep=False)
    window.spelling_action.trigger()
    qapp.processEvents()
    assert not window.isWindowModified()
    assert not window.recovery_timer.isActive()
