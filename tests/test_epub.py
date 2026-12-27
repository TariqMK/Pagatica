"""Tests for writing EPUB files and checking them."""

import zipfile

import pytest

from pagatica.book import Book, Chapter
from pagatica.check import check_epub
from pagatica.epub import ExportCancelled, ExportError, write_epub


def sample_book(tmp_path, cover=True):
    book = Book(
        title="The Harbour Keeper",
        author="Mara Ellison; Tom Reed",
        language="en-GB",
        description="A lighthouse story.",
    )
    book.chapters = [Chapter("Arrival", "Text *one*."), Chapter("Low tide", "Text two.")]
    if cover:
        c = tmp_path / "cover.png"
        c.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x06@\x00\x00\n\x00")
        book.cover = c
    return book


def test_epub_structure_passes_checks(tmp_path):
    out = tmp_path / "book.epub"
    result = write_epub(sample_book(tmp_path), out)
    assert result.chapters == 2 and out.exists()
    assert check_epub(out) == []
    with zipfile.ZipFile(out) as zf:
        first = zf.infolist()[0]
        assert first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED
        opf = zf.read("OEBPS/content.opf").decode()
        assert opf.count("<dc:creator") == 2
        assert 'properties="cover-image"' in opf
        assert "OEBPS/cover.xhtml" in zf.namelist()


def test_subtitle_is_a_second_title(tmp_path):
    book = sample_book(tmp_path)
    out = tmp_path / "book.epub"
    for subtitle, titles in (("", 1), ("Lamps & tides", 2)):
        book.subtitle = subtitle
        write_epub(book, out)
        assert check_epub(out) == []
        with zipfile.ZipFile(out) as zf:
            opf = zf.read("OEBPS/content.opf").decode()
        assert opf.count("<dc:title") == titles
    assert opf.index("The Harbour Keeper</dc:title>") < opf.index("Lamps &amp; tides</dc:title>")
    assert 'refines="#subtitle" property="title-type">subtitle<' in opf


def test_no_chapters_is_refused(tmp_path):
    with pytest.raises(ExportError, match="no chapters"):
        write_epub(Book(title="Empty"), tmp_path / "x.epub")


def test_cancel_leaves_existing_file_untouched(tmp_path):
    out = tmp_path / "book.epub"
    out.write_bytes(b"original")
    with pytest.raises(ExportCancelled):
        write_epub(sample_book(tmp_path), out, progress=lambda done, total, what: done < 1)
    assert out.read_bytes() == b"original"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["book.epub", "cover.png"]


def test_check_epub_finds_broken_files(tmp_path):
    bad = tmp_path / "bad.epub"
    with zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
    messages = " ".join(i.message for i in check_epub(bad))
    assert "must not be compressed" in messages and "container.xml" in messages
    notzip = tmp_path / "notzip.epub"
    notzip.write_text("hello")
    assert "isn't a readable" in check_epub(notzip)[0].message


def test_right_to_left_languages(tmp_path):
    book = sample_book(tmp_path, cover=False)
    book.language = "ur"
    out = tmp_path / "rtl.epub"
    write_epub(book, out)
    with zipfile.ZipFile(out) as zf:
        assert 'page-progression-direction="rtl"' in zf.read("OEBPS/content.opf").decode()
        assert 'dir="rtl"' in zf.read("OEBPS/ch001.xhtml").decode()
    assert check_epub(out) == []
