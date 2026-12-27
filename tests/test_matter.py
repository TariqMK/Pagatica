import zipfile

from pagatica import matter
from pagatica.book import Book, Chapter, chapter_labels, load_project, save_project
from pagatica.check import check_book, check_epub
from pagatica.epub import write_epub


def book():
    b = Book(title="Harbour", author="Ada Moss; Ben Lee", language="en")
    b.chapters = [Chapter("Arrival", "Text."), Chapter("", "More.")]
    for kind in ("about", "dedication", "copyright", "title", "afterword"):
        b.chapters.insert(matter.place_for(b.chapters, kind), matter.new_page(kind, b))
    return b


def test_pages_go_in_book_order():
    assert [c.kind for c in book().chapters] == [
        "title", "copyright", "dedication", "", "", "afterword", "about",
    ]  # fmt: skip


def test_details_fill_the_pages_and_empty_ones_are_left_out():
    title = book().chapters[0]
    assert title.text == "# Harbour\n\nAda Moss and Ben Lee"
    assert "Published by" not in book().chapters[1].text


def test_title_page_has_the_subtitle_under_the_title():
    b = Book(title="Harbour", subtitle="A novel", author="Ada Moss")
    assert matter.new_page("title", b).text == "# Harbour\n\nA novel\n\nAda Moss"


def test_chapter_numbers_skip_pages():
    assert chapter_labels(book())[4] == "Chapter 2"


def test_new_chapters_stay_between_the_matter():
    b = book()
    assert matter.chapter_place(b.chapters, 0) == 3
    assert matter.chapter_place(b.chapters, 3) == 4
    assert matter.chapter_place(b.chapters, 6) == 5
    assert matter.chapter_place([], -1) == 0


def test_epub_marks_each_page(tmp_path):
    b = book()
    out = tmp_path / "b.epub"
    assert write_epub(b, out).chapters == 2
    with zipfile.ZipFile(out) as zf:
        pages = [zf.read(n).decode() for n in sorted(zf.namelist()) if "/ch" in n]
    assert 'epub:type="titlepage"' in pages[0] and pages[0].count("<h1") == 1
    assert 'epub:type="copyright-page"' in pages[1] and "<h1" not in pages[1]
    assert 'epub:type="chapter"' in pages[3]
    assert check_epub(out) == []


def test_kind_is_saved_and_unknown_kinds_are_chapters(tmp_path):
    b = book()
    b.chapters[0].kind = "from-the-future"
    path = tmp_path / "b.pagatica"
    save_project(b, path)
    back = load_project(path)
    assert [c.kind for c in back.chapters] == [c.kind for c in b.chapters]
    assert matter.page_of(back.chapters[0]) is None
    write_epub(back, tmp_path / "b.epub")


def test_old_title_on_the_title_page_is_a_warning():
    b = book()
    b.title = "Haven"
    assert any("title page" in i.message for i in check_book(b))
