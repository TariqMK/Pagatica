"""Tests for the symbols: the font that has them all, and when it goes into a book."""

import zipfile

import pytest

from pagatica.book import Book, Chapter
from pagatica.check import check_epub
from pagatica.epub import write_epub
from pagatica.fonts import FONTS, VARIANTS
from pagatica.symbols import EVERYDAY, GROUPS, SYMBOLS, font_file


def lacks(path, symbols):
    from PySide6.QtGui import QRawFont

    font = QRawFont(str(path), 20)
    assert font.isValid()
    return {s for s in symbols if not font.supportsCharacter(ord(s))}


def exported(tmp_path, text, **details):
    out = tmp_path / "book.epub"
    write_epub(Book(title="T", author="A", chapters=[Chapter("One", text)], **details), out)
    assert check_epub(out) == []
    with zipfile.ZipFile(out) as zf:
        css = zf.read("OEBPS/style.css").decode()
        return "OEBPS/fonts/symbols.ttf" in zf.namelist(), css


def test_the_list_has_each_symbol_once_with_a_name():
    entries = [e for _, group in GROUPS for e in group]
    assert len(entries) == len(SYMBOLS) and SYMBOLS >= EVERYDAY
    assert all(len(s) == 1 and name.strip() == name and name for s, name in entries)


def test_the_symbol_font_has_every_symbol(qapp):
    assert lacks(font_file(), SYMBOLS) == set()
    licence = font_file().with_name("OFL.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License" in licence


@pytest.mark.parametrize("key", list(FONTS))
def test_every_book_font_has_the_everyday_symbols(qapp, key):
    for variant in VARIANTS:
        assert lacks(FONTS[key].file(variant), EVERYDAY) == set()


@pytest.mark.parametrize("text", ["A star ★ here.", "A star &#9733; here."])
def test_the_symbol_font_goes_in_after_the_books_own(tmp_path, text):
    has, css = exported(tmp_path, text, font="lora")
    assert has and 'font-family: "Lora", "Pagatica Symbols", serif' in css
    has, css = exported(tmp_path, text)  # The reader's own font still draws the letters
    assert has and 'font-family: serif, "Pagatica Symbols"' in css


def test_a_book_without_rare_symbols_stays_as_it_was(tmp_path):
    has, css = exported(tmp_path, "“Quoted” — and © 2027…", font="lora")
    assert not has and "Pagatica Symbols" not in css


def test_letters_keep_their_own_font_and_weight(qapp):
    from PySide6.QtGui import QFont, QFontInfo

    from pagatica.ui import theme

    plain = theme.ui_font(weight=QFont.Weight.Medium)
    both = theme.with_symbols(QFont(plain))
    assert QFontInfo(both).family() == QFontInfo(plain).family() != theme.symbol_family()
    assert QFontInfo(both).weight() == QFontInfo(plain).weight()
