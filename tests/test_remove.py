"""Removing chapters and pages: the button on a card, the question, the wording and undo."""

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from pagatica import matter
from pagatica.book import Book, Chapter


@pytest.fixture
def book(window, qapp):
    b = Book(title="T", author="A", chapters=[Chapter("One", "some words"), Chapter("Two")])
    b.chapters.insert(0, matter.new_page("title", b))
    window.load_book(b, None)
    window.resize(1280, 800)
    window.show()
    qapp.processEvents()
    return b


def answer(monkeypatch, button):
    asked = []

    def run(box):
        asked.append(box.text())
        next(b for b in box.buttons() if b.text().replace("&", "") == button).click()

    monkeypatch.setattr(QMessageBox, "exec", run)
    return asked


def hover(window, row):
    lst = window.chapter_list
    at = QPointF(lst.visualItemRect(lst.item(row)).center())
    none = Qt.MouseButton.NoButton
    event = QMouseEvent(
        QEvent.Type.MouseMove, at, lst.viewport().mapToGlobal(at), none, none,
        Qt.KeyboardModifier.NoModifier,
    )  # fmt: skip
    window.remove_button.eventFilter(lst.viewport(), event)
    return window.remove_button


def titles(window):
    return [c.title for c in window.book.chapters]


def test_menus_name_what_they_remove(window, book):
    window.select_chapter(book.chapters[0].id)
    assert window.remove_action.text() == "Remove Page"
    assert window.up_action.text() == "Move Page Up"
    window.select_chapter(book.chapters[1].id)
    assert window.remove_action.text() == "Remove Chapter"
    assert window.down_action.text() == "Move Chapter Down"


def test_button_removes_the_card_under_the_mouse_and_keeps_the_open_one(
    window, book, monkeypatch, qapp
):
    asked = answer(monkeypatch, "Remove Page")
    window.select_chapter(book.chapters[2].id)
    assert window.remove_button.isHidden()
    button = hover(window, 0)
    assert button.isVisible() and button.accessibleName() == "Remove Title Page"
    QTest.mouseClick(button, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert asked == ["Remove “Title Page” from the book?"]
    assert titles(window) == ["One", "Two"]
    assert window.chapter(window.current_id).title == "Two"
    assert window.undo_stack.undoText() == "Remove Page"
    assert button.isHidden()

    assert window.note_undo.isVisible()
    window.note_undo.click()
    assert titles(window) == ["Title Page", "One", "Two"]
    assert window.note_undo.isHidden() and window.statusBar().isHidden()


def test_cancel_keeps_it(window, book, monkeypatch):
    asked = answer(monkeypatch, "Cancel")
    window.select_chapter(book.chapters[1].id)
    window.remove_action.trigger()
    assert asked == ["Remove “One” from the book?"]
    assert titles(window) == ["Title Page", "One", "Two"]
    assert not window.undo_stack.canUndo()


def test_undo_in_the_note_goes_away_after_another_change(window, book):
    window.remove_chapter(book.chapters[0].id)
    assert window.note_undo.isVisible()
    window.add_chapter()
    assert window.note_undo.isHidden()


def test_button_hides_when_a_drag_may_start(window, book, qapp):
    button = hover(window, 1)
    assert button.isVisible()
    window.remove_button.eventFilter(None, QEvent(QEvent.Type.MouseButtonPress))
    assert button.isHidden()
