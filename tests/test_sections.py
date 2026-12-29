"""Sections that hold chapters: the model, moving them, the EPUB, Check and the window."""

import re
import zipfile
from xml.etree import ElementTree as ET

import pytest
from PySide6.QtCore import QModelIndex

from pagatica import epubcheck, matter
from pagatica.book import SECTION, Book, Chapter, chapter_labels, load_project, save_project
from pagatica.check import check_book, check_epub
from pagatica.epub import write_epub
from pagatica.ui.cards import CHAPTER_GROUP, CHAPTER_NUMBER


def entries(spec):
    """Upper case is a section, lower case a chapter, < a front page and > a back page."""
    kinds = {"<": "introduction", ">": "about"}
    return [
        Chapter(c, "Text.", kind=kinds.get(c, SECTION if c.isupper() else ""), id=c) for c in spec
    ]


def spec(chapters):
    return "".join(c.id for c in chapters)


def book(text="<aBcdEf>", **details):
    return Book(title="Habits", author="Ada Moss", chapters=entries(text), **details)


def test_a_section_holds_what_follows_up_to_the_next_section_or_back_matter():
    chapters = entries("<aBcdEf>g")
    assert (
        matter.inside_section(chapters)
        == [False, False, False, True, True, False, True] + [False] * 2
    )
    assert matter.section_end(chapters, 2) == 5


def test_sections_and_chapters_are_numbered_apart():
    b = book("AbCd")
    for ch in b.chapters:
        ch.title = ""
    assert chapter_labels(b) == ["Section 1", "Chapter 1", "Section 2", "Chapter 2"]


@pytest.mark.parametrize(
    "before, at, step, after",
    [
        ("AbCd", 2, -1, "CdAb"),
        ("AbCd", 0, 1, "CdAb"),
        ("abCd", 2, -1, "aCbd"),  # Takes in the chapter above it
        ("<Ab", 1, -1, None),
        ("Ab>", 0, 1, None),
        ("AbC", 1, 1, "ACb"),  # A chapter moves into the next section
        ("Ab", 1, -1, "bA"),  # and out of the first one
        ("ab", 1, 1, None),
        ("ab", 0, -1, None),
    ],
)
def test_moving_one_step(before, at, step, after):
    moved = matter.stepped(entries(before), at, step)
    assert (spec(moved) if moved else None) == after


@pytest.mark.parametrize(
    "chapters, at, before, after",
    [
        ("AbcDe", 3, 0, "DeAbc"),
        ("AbcDeFg", 5, 1, "AbcFgDe"),  # Not into the middle of another section
        ("AbcDe", 3, 2, "AbDce"),  # Among the chapters just above: starts earlier
        ("AbcDe", 0, 2, "bAcDe"),  # Among its own chapters: starts later
        ("AbcDe>", 0, 5, "DeAbc>"),
        ("<abCd", 3, 0, "<Cabd"),  # Never takes in the front matter
        ("<Cd", 1, 0, "<Cd"),
    ],
)
def test_dropping_a_section(chapters, at, before, after):
    assert spec(matter.dropped_section(entries(chapters), at, before)) == after


def test_nothing_is_lost_wherever_a_section_goes():
    chapters = entries("<abCdeFGh>i")
    for at in (3, 6, 7):
        for before in range(len(chapters) + 1):
            after = matter.dropped_section(chapters, at, before)
            assert sorted(spec(after)) == sorted(spec(chapters))
        for step in (-1, 1):
            after = matter.stepped(chapters, at, step)
            assert after is None or sorted(spec(after)) == sorted(spec(chapters))


def test_saved_and_opened_again(tmp_path):
    path = tmp_path / "b.pagatica"
    save_project(book(), path)
    assert [c.kind for c in load_project(path).chapters] == [c.kind for c in book().chapters]


@pytest.mark.parametrize("language", ["en", "ur"])
def test_the_epub_nests_chapters(tmp_path, language):
    b = book(language=language)
    b.chapters.insert(0, matter.new_page("contents", b))
    b.chapters[3].text = ""  # A section needs no text of its own
    out = tmp_path / "b.epub"
    assert write_epub(b, out).chapters == 4
    with zipfile.ZipFile(out) as zf:
        read = {n.split("/")[-1]: zf.read(n).decode() for n in zf.namelist() if "images" not in n}
    x = "{http://www.w3.org/1999/xhtml}"

    def tree(ol):
        return [
            (li.find(f"{x}a").text, [a for a, _ in tree(li.find(ol.tag))])
            if li.find(ol.tag) is not None
            else (li.find(f"{x}a").text, [])
            for li in ol
        ]

    wanted = [("<", []), ("a", []), ("B", ["c", "d"]), ("E", ["f"]), (">", [])]
    nav = ET.fromstring(read["nav.xhtml"])
    assert tree(nav.find(f".//{x}nav/{x}ol")) == [("Contents", []), *wanted]
    page = ET.fromstring(read["ch001.xhtml"])
    assert tree(page.find(f".//{x}ul")) == wanted
    ncx = ET.fromstring(read["toc.ncx"])
    n = "{http://www.daisy.org/z3986/2005/ncx/}"
    points = ncx.findall(f"{n}navMap/{n}navPoint")
    assert [len(p.findall(f"{n}navPoint")) for p in points] == [0, 0, 0, 2, 1, 0]
    orders = [int(p.get("playOrder")) for p in ncx.iter(f"{n}navPoint")]
    assert orders == list(range(1, 10))
    assert 'epub:type="part"' in read["ch004.xhtml"]
    assert "section.part" in read["style.css"]
    assert check_epub(out) == []
    if epubcheck.available():
        assert epubcheck.run(out)[1] == []


def test_a_book_without_sections_has_the_same_stylesheet_as_before(tmp_path):
    out = tmp_path / "b.epub"
    write_epub(book("ab"), out)
    with zipfile.ZipFile(out) as zf:
        assert "section.part" not in zf.read("OEBPS/style.css").decode()


def test_check_asks_for_chapters_but_not_for_text():
    b = book("AbC")
    b.chapters[0].text = b.chapters[2].text = ""
    issues = [(i.message, i.where) for i in check_book(b)]
    assert issues == [("This section has no chapters.", "C")]


# ---- The window --------------------------------------------------------------------------------


def shown(window):
    lst = window.chapter_list
    return [
        (lst.item(r).data(CHAPTER_GROUP), lst.item(r).data(CHAPTER_NUMBER))
        for r in range(lst.count())
    ]


def test_adding_sections_and_chapters_in_turn(window):
    window.load_book(book("ab"), None)
    window.select_chapter("a")
    window.section_action.trigger()
    assert [c.title for c in window.book.chapters] == ["a", "Section 1", "b"]
    assert window.chapter_heading.text() == "Section 1 of 1 · Section 1"
    assert window.chapter_meta.text() == "1 chapter · 1 word"
    assert window.chapter_title.placeholderText() == "Section title"
    window.section_action.trigger()  # After the first one's chapters
    window.add_chapter()
    assert [c.kind for c in window.book.chapters] == ["", SECTION, "", SECTION, ""]
    assert shown(window) == [
        ("", "1"), ("start", "Section"), ("end", "2"), ("start", "Section"), ("end", "3"),
    ]  # fmt: skip
    for _ in range(3):
        window.undo_stack.undo()
    assert spec(window.book.chapters) == "ab"


def test_starting_a_section_at_a_chapter(window):
    window.load_book(book("abc"), None)
    window.select_chapter("b")
    window.section_here_action.trigger()
    assert [c.title for c in window.book.chapters] == ["a", "Section 1", "b", "c"]
    assert not window.section_here_action.isEnabled()  # The section itself is open now


def test_removing_a_section_keeps_its_chapters(window):
    window.load_book(book("AbCd"), None)
    window.select_chapter("C")
    assert window.remove_action.text() == "Remove Section"
    window.remove_chapter()
    assert spec(window.book.chapters) == "Abd"


def test_dragging_a_section_takes_its_chapters(window, qapp):
    window.load_book(book("AbCde"), None)
    window.select_chapter("C")
    assert window.chapter_list.model().moveRows(QModelIndex(), 2, 1, QModelIndex(), 0)
    qapp.processEvents()
    assert spec(window.book.chapters) == "CdeAb"
    assert window.undo_stack.undoText() == "Move Section"
    window.undo_stack.undo()
    assert spec(window.book.chapters) == "AbCde"


def test_a_drop_that_changes_nothing_puts_the_card_back(window, qapp):
    window.load_book(book("<Cd"), None)
    window.select_chapter("C")
    assert window.chapter_list.model().moveRows(QModelIndex(), 1, 1, QModelIndex(), 0)
    qapp.processEvents()
    lst = window.chapter_list
    assert [lst.item(r).text() for r in range(3)] == ["<", "C", "d"]
    assert not window.undo_stack.canUndo() and not window.isWindowModified()


def test_contents_page_preview_sets_chapters_in(window):
    window.load_book(book("aBc"), None)
    window.add_page("contents")
    doc = window.page.document()
    margins = {}
    block = doc.begin()
    while block.isValid():
        margins[block.text()] = block.blockFormat().leftMargin()
        block = block.next()
    assert margins["c"] > margins["B"] == margins["a"]
    assert re.search("B", window.page.toPlainText())
