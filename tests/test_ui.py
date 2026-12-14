"""Tests for the main window: chapters, undo, preview and the self-test."""

import subprocess
import sys

from pagatica.book import Book, Chapter


def ids(window):
    return [c.title for c in window.book.chapters]


def test_add_remove_and_undo(window):
    window.load_book(Book(title="T", chapters=[Chapter("One", "a"), Chapter("Two", "b")]), None)
    window.select_chapter(window.book.chapters[0].id)
    window.add_chapter()
    assert ids(window) == ["One", "Chapter 3", "Two"]
    window.remove_chapter()
    assert ids(window) == ["One", "Two"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Chapter 3", "Two"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Two"]


def test_removed_chapter_comes_back_with_its_text(window):
    window.load_book(Book(chapters=[Chapter("One", "keep this text")]), None)
    window.remove_chapter()
    assert window.book.chapters == []
    window.undo_stack.undo()
    assert window.book.chapters[0].text == "keep this text"


def test_move_chapter(window):
    window.load_book(Book(chapters=[Chapter("One"), Chapter("Two"), Chapter("Three")]), None)
    window.select_chapter(window.book.chapters[2].id)
    window.move_chapter(-1)
    assert ids(window) == ["One", "Three", "Two"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Two", "Three"]


def test_editing_updates_chapter_and_preview(window, qapp):
    window.load_book(Book(chapters=[Chapter("One", "")]), None)
    window.editor.setPlainText("The *lamp* was lit.")
    window.refresh_preview()
    assert window.book.chapters[0].text == "The *lamp* was lit."
    assert window.isWindowModified()
    assert "lamp" in window.page.toPlainText()


def test_import_files_appends_in_natural_order(window, tmp_path):
    for name in ("ch10.md", "ch2.md", "notes.docx"):
        (tmp_path / name).write_text(f"# {name}\n\ntext", encoding="utf-8")
    window.load_book(Book(), None)
    window.import_files([tmp_path / "ch10.md", tmp_path / "ch2.md"])
    assert ids(window) == ["ch2.md", "ch10.md"]


def test_self_test_runs_from_source():
    result = subprocess.run(
        [sys.executable, "-m", "pagatica", "--self-test"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().splitlines()[-1] == "Pagatica v0.0.0.dev0"


def test_dragging_a_chapter_reorders_the_book(window, qapp):
    from PySide6.QtCore import QModelIndex

    window.load_book(Book(chapters=[Chapter("One"), Chapter("Two"), Chapter("Three")]), None)
    model = window.chapter_list.model()
    assert model.moveRows(QModelIndex(), 0, 1, QModelIndex(), 3)  # What a drop does
    qapp.processEvents()
    assert ids(window) == ["Two", "Three", "One"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Two", "Three"]
