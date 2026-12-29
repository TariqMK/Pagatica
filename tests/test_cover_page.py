"""The cover page must fit one screen. Its picture is limited to 100% of the height around it,
which reading apps ignore unless every element around the picture has a height."""

import re
import zipfile

import pytest

from pagatica import epubcheck
from pagatica.book import Book, Chapter
from pagatica.epub import write_epub
from pagatica.styles import STYLES, epub_css
from pagatica.ui import plain_cover


def rule(css, selector):
    return " ".join(
        body for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
        if selector in [n.strip() for n in names.split(",")]
    )  # fmt: skip


@pytest.mark.parametrize("key", list(STYLES))
def test_everything_around_the_cover_has_a_height(key):
    css = epub_css(key)
    for selector in ("html.cover", "html.cover body", "section.cover"):
        assert "height: 100%" in rule(css, selector), selector
    picture = rule(css, "section.cover img")
    assert "max-height: 100%" in picture and "max-width: 100%" in picture
    assert "display: block" in picture  # Inline, the line under it can start a new page


@pytest.mark.parametrize("language", ["en", "ar"])
@pytest.mark.parametrize("own_picture", [False, True])
def test_only_the_cover_page_is_marked(tmp_path, qapp, language, own_picture):
    book = Book(title="Harbour", author="Ada Moss", language=language)
    book.chapters = [Chapter("One", "Text.")]
    png = plain_cover.png(book)
    if own_picture:
        book.cover = tmp_path / "cover.png"
        book.cover.write_bytes(png)
    out = tmp_path / "b.epub"
    write_epub(book, out, plain_cover=png)
    with zipfile.ZipFile(out) as zf:
        assert '<html class="cover" ' in zf.read("OEBPS/cover.xhtml").decode()
        assert 'class="cover"' not in zf.read("OEBPS/ch001.xhtml").decode()
    if epubcheck.available():
        assert epubcheck.run(out)[1] == []
