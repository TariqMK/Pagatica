"""Tests for the automatic Contents page: what it lists, the EPUB, Check and the window."""

import re
import zipfile

import pytest
from PySide6.QtCore import QUrl

from pagatica import epubcheck, matter
from pagatica.book import Book, Chapter, load_project, save_project
from pagatica.check import check_book, check_epub
from pagatica.epub import write_epub
from pagatica.ui.cards import CHAPTER_EXCERPT


def make(*kinds, language="en"):
    b = Book(title="Harbour", author="Ada Moss", language=language)
    b.chapters = [Chapter("Arrival & after", "Text."), Chapter("", "More.")]
    for kind in kinds:
        b.chapters.insert(matter.place_for(b.chapters, kind), matter.new_page(kind, b))
    for ch in b.chapters:
        if ch.kind and not matter.is_automatic(ch) and not ch.text:
            ch.text = "Some words."
    return b


ALL = ("title", "copyright", "dedication", "epigraph", "contents", "foreword", "about")


def pages(path):
    with zipfile.ZipFile(path) as zf:
        return {n.split("/")[-1]: zf.read(n).decode() for n in zf.namelist() if n[-4:] != ".png"}


def test_it_lists_chapters_and_pages_with_a_heading():
    b = make(*ALL)
    assert [c.kind for c in b.chapters] == [*ALL[:-1], "", "", "about"]
    names = [name for _i, name in matter.contents_entries(b)]
    assert names == ["Foreword", "Arrival & after", "Chapter 2", "About the Author"]


@pytest.mark.parametrize("language", ["en", "ur"])
def test_the_page_in_the_book_links_to_each_chapter(tmp_path, language):
    b = make(*ALL, language=language)
    out = tmp_path / "b.epub"
    assert write_epub(b, out).chapters == 2
    files = pages(out)
    links = re.findall(r'<li><a href="([^"]+)">([^<]+)</a></li>', files["ch005.xhtml"])
    assert links == [
        ("ch006.xhtml", "Foreword"),
        ("ch007.xhtml", "Arrival &amp; after"),
        ("ch008.xhtml", "Chapter 2"),
        ("ch009.xhtml", "About the Author"),
    ]
    assert "ul.contents" in files["style.css"]
    assert check_epub(out) == []
    if epubcheck.available():
        assert epubcheck.run(out)[1] == []


def test_a_book_without_the_page_has_the_same_stylesheet_as_before(tmp_path):
    out = tmp_path / "b.epub"
    write_epub(make("title"), out)
    assert "contents" not in pages(out)["style.css"]


def test_it_follows_a_renamed_and_moved_chapter(tmp_path):
    b = make("contents")
    b.chapters[1].title = "Landfall"
    b.chapters[1], b.chapters[2] = b.chapters[2], b.chapters[1]
    assert matter.contents_entries(b) == [(1, "Chapter 1"), (2, "Landfall")]


def test_check_does_not_call_it_empty():
    messages = [i.message for i in check_book(make("contents"))]
    assert "This chapter is empty." not in messages
    b = Book(title="T", author="A")
    b.chapters = [matter.new_page("contents", b)]
    assert "This page has no chapters to list." in [i.message for i in check_book(b)]


def test_a_page_with_nothing_to_list_is_still_valid(tmp_path):
    b = Book(title="T", author="A")
    b.chapters = [matter.new_page("contents", b)]
    write_epub(b, tmp_path / "b.epub")
    assert "<ul" not in pages(tmp_path / "b.epub")["ch001.xhtml"]
    assert check_epub(tmp_path / "b.epub") == []


def test_it_is_saved_without_its_list(tmp_path):
    path = tmp_path / "b.pagatica"
    save_project(make("contents"), path)
    page = load_project(path).chapters[0]
    assert matter.is_automatic(page) and page.text == ""


def test_window_shows_the_list_and_keeps_it_current(window, qapp):
    window.load_book(make(), None)
    window.add_page("contents")
    page = window.chapter(window.current_id)
    assert page.kind == "contents"
    assert window.editor.isReadOnly() and window.format_combo.isHidden()
    assert not window.bold_action.isEnabled() and not window.picture_action.isEnabled()
    assert window._markdown_chapter() is None
    assert window.page.toPlainText().splitlines() == ["Contents", "Arrival & after", "Chapter 2"]

    first = window.book.chapters[1]
    window.on_preview_link(QUrl(f"chapter:{first.id}"))
    assert window.current_id == first.id
    assert not window.editor.isReadOnly() and not window.format_combo.isHidden()
    assert window.bold_action.isEnabled()

    window.chapter_title.setText("Landfall")
    window.on_chapter_title_edited("Landfall")
    window.refresh_counts()
    assert "Landfall" in window.chapter_list.item(0).data(CHAPTER_EXCERPT)
    window.move_chapter(1)
    window.select_chapter(page.id)
    assert window.page.toPlainText().splitlines() == ["Contents", "Chapter 1", "Landfall"]
    window.undo_stack.undo()
    window.select_chapter(page.id)
    assert window.page.toPlainText().splitlines()[1] == "Landfall"
