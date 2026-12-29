"""Pages made from the book's details keep up with them until the writer edits the page, and
Check names the pages that would be blank."""

import zipfile

import pytest

from pagatica import matter
from pagatica.book import Book, Chapter
from pagatica.check import check_book
from pagatica.epub import write_epub


def make(book, *kinds):
    for kind in kinds:
        book.chapters.insert(matter.place_for(book.chapters, kind), matter.new_page(kind, book))
    return book


def page(window, kind):
    return next(c for c in window.book.chapters if c.kind == kind)


def messages(book, where):
    return [i.message for i in check_book(book) if i.where == where]


def test_title_page_added_before_the_details_is_not_blank(window, tmp_path):
    """A reported bug: the exported book had a blank screen after the cover."""
    window.load_book(Book(chapters=[Chapter("One", "Text.")]), None)
    window.add_page("title")
    assert page(window, "title").text == ""
    window.title_edit.setText("Complete Works")
    window.author_edit.setText("A. Writer")
    window.on_details_edited()
    assert page(window, "title").text == "# Complete Works\n\nA. Writer"
    assert window.editor.toPlainText() == "# Complete Works\n\nA. Writer"
    write_epub(window.book, tmp_path / "b.epub")
    with zipfile.ZipFile(tmp_path / "b.epub") as zf:
        assert "<h1>Complete Works</h1>" in zf.read("OEBPS/ch001.xhtml").decode()


def test_pages_follow_every_detail_as_it_is_typed(window):
    window.load_book(make(Book(chapters=[Chapter("One", "x")]), "title", "copyright"), None)
    for i in range(1, 6):
        window.title_edit.setText("Haven"[:i])
        window.on_details_edited()
    window.subtitle_edit.setText("A novel")
    window.author_edit.setText("Ada Moss; Ben Lee")
    window.publisher_edit.setText("Quay")
    window.on_details_edited()
    assert page(window, "title").text == "# Haven\n\nA novel\n\nAda Moss and Ben Lee\n\nQuay"
    text = page(window, "copyright").text
    assert "Ada Moss and Ben Lee" in text and text.endswith("Published by Quay")


@pytest.mark.parametrize("kind", ["title", "copyright", "about"])
def test_an_edited_page_is_never_changed(window, kind):
    window.load_book(make(Book(title="T", author="A"), kind), None)
    page(window, kind).text += "\n\nMy own line."
    mine = page(window, kind).text
    window.title_edit.setText("Other")
    window.author_edit.setText("Someone")
    window.on_details_edited()
    assert page(window, kind).text == mine


def test_the_copyright_year_stays():
    b = make(Book(title="T", author="A"), "copyright")
    b.chapters[0].text = matter._filled("copyright", b, "2019")
    before = Book(title="T", author="A")
    b.author = "B"
    assert matter.follow_details(b, before) == b.chapters
    assert b.chapters[0].text.startswith("Copyright © 2019 B")


def test_a_saved_blank_title_page_is_filled_in_when_the_book_opens(window):
    b = Book(title="T", author="A", chapters=[Chapter("Title Page", "", kind="title")])
    window.load_book(b, None)
    assert b.chapters[0].text == "# T\n\nA"
    assert window.isWindowModified()
    window.load_book(make(Book(title="T", author="A"), "title", "copyright"), None)
    assert not window.isWindowModified()


def test_empty_pages_still_export_and_check_names_them(tmp_path):
    b = make(Book(title="T", author="A", chapters=[Chapter("One")]), "dedication", "foreword")
    b.chapters[0].text = ""
    assert messages(b, "Dedication") == ["This page is empty. Readers will see a blank page."]
    assert messages(b, "Foreword") == ["This page has a heading but no text."]
    assert messages(b, "One") == ["This chapter is empty."]
    write_epub(b, tmp_path / "b.epub")
    with zipfile.ZipFile(tmp_path / "b.epub") as zf:
        assert sum("/ch0" in n for n in zf.namelist()) == 3


def test_a_blank_title_page_gives_one_warning():
    b = Book(title="T", author="A", chapters=[Chapter("Title Page", "", kind="title")])
    assert len(messages(b, "Title Page")) == 1
