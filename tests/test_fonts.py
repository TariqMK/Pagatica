"""Tests for book fonts: bundled files, embedding in the EPUB and saving in projects."""

import zipfile

import pytest

from pagatica.book import Book, Chapter, load_project, save_project
from pagatica.check import check_epub
from pagatica.epub import write_epub
from pagatica.fonts import FONTS, VARIANTS, variants_used


@pytest.mark.parametrize("key", list(FONTS))
def test_every_font_has_four_files_and_a_licence(key):
    font = FONTS[key]
    for variant in VARIANTS:
        assert font.file(variant).stat().st_size > 10_000
    assert "SIL Open Font License" in (font.folder() / "OFL.txt").read_text(encoding="utf-8-sig")


@pytest.mark.parametrize(
    ("pages", "expected"),
    [
        (["<p>Plain.</p>"], ["Regular"]),
        (["<p>An <em>italic</em> word.</p>"], ["Regular", "Italic"]),
        (["<p><strong>Bold</strong></p>"], ["Regular", "Bold"]),
        (["<blockquote><p>Q</p></blockquote>", "<b>x</b>"], VARIANTS),
    ],
)
def test_only_used_variants_are_embedded(pages, expected):
    assert variants_used(pages) == list(expected)


def test_chosen_font_is_embedded_and_passes_checks(tmp_path):
    book = Book(title="Fonts", author="A. Writer", font="lora")
    book.chapters = [Chapter("One", "Text with *italics*.")]
    out = tmp_path / "book.epub"
    write_epub(book, out)
    assert check_epub(out) == []
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        css = zf.read("OEBPS/style.css").decode()
        opf = zf.read("OEBPS/content.opf").decode()
    assert "OEBPS/fonts/lora-Regular.ttf" in names
    assert "OEBPS/fonts/lora-Italic.ttf" in names
    assert "OEBPS/fonts/lora-Bold.ttf" not in names
    assert 'font-family: "Lora", serif' in css
    assert css.count("@font-face") == 2
    assert 'media-type="font/ttf"' in opf


def test_no_font_embeds_nothing(tmp_path):
    book = Book(title="Plain", author="A. Writer")
    book.chapters = [Chapter("One", "Text.")]
    out = tmp_path / "book.epub"
    write_epub(book, out)
    with zipfile.ZipFile(out) as zf:
        assert not any(n.startswith("OEBPS/fonts/") for n in zf.namelist())
        assert "@font-face" not in zf.read("OEBPS/style.css").decode()


def test_otf_font_uses_otf_media_type(tmp_path):
    book = Book(title="Fonts", author="A. Writer", font="opendyslexic")
    book.chapters = [Chapter("One", "Text.")]
    out = tmp_path / "book.epub"
    write_epub(book, out)
    with zipfile.ZipFile(out) as zf:
        assert 'media-type="font/otf"' in zf.read("OEBPS/content.opf").decode()


def test_font_is_saved_in_the_project(tmp_path):
    path = tmp_path / "book.pagatica"
    save_project(Book(title="T", font="literata"), path)
    assert load_project(path).font == "literata"


def test_unknown_font_falls_back_to_default(tmp_path):
    book = Book(title="T", author="A", font="not-a-font")
    book.chapters = [Chapter("One", "Text.")]
    out = tmp_path / "book.epub"
    write_epub(book, out)
    assert check_epub(out) == []
