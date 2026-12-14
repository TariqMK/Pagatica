"""Tests for turning chapters into well-formed XHTML."""

from xml.etree import ElementTree as ET

from pagatica.book import TEXT, Chapter
from pagatica.convert import ImageRegistry, chapter_body


def body(chapter, **kw):
    kw.setdefault("images", ImageRegistry())
    return chapter_body(chapter, **kw)


def parse(html):
    return ET.fromstring(f'<div xmlns="http://www.w3.org/1999/xhtml">{html}</div>')


def test_markdown_becomes_well_formed_xhtml():
    md = (
        'Quotes "here" -- & <b>bold</b> &nbsp; x<br>y\n\n<script>alert(1)</script>\n\n'
        '<div onclick="x()">z</div>'
    )
    out = body(Chapter("One", md)).html
    parse(out)
    assert "script" not in out and "alert" not in out and "onclick" not in out
    assert "“here”" in out and "&amp;" in out and "<br/>" in out


def test_title_heading_added_once():
    assert body(Chapter("One", "Text")).html.startswith('<h1 class="chapter-title">One</h1>')
    out = body(Chapter("One", "# Own heading\n\nText")).html
    assert out.count("<h1") == 1 and "Own heading" in out


def test_first_paragraph_after_heading_is_marked():
    out = body(Chapter("One", "First\n\nSecond")).html
    assert '<p class="first">First</p>' in out and "<p>Second</p>" in out


def test_footnote_ids_have_no_colons():
    out = body(Chapter("One", "Text[^1]\n\n[^1]: Note")).html
    assert 'id="fn-1"' in out and "fn:1" not in out


def test_links_between_imported_files_point_to_chapters():
    ch = Chapter(
        "One", "[next](02-tide.md#top) [web](https://example.org) [bad](js:x) [lost](missing.md)"
    )
    out = body(ch, link_map={"02-tide.md": "ch002.xhtml"})
    assert 'href="ch002.xhtml#top"' in out.html
    assert 'href="https://example.org"' in out.html
    assert "js:x" not in out.html
    assert any("missing.md" in n for n in out.notes)


def test_images_are_collected_or_reported(tmp_path):
    pic = tmp_path / "map.png"
    pic.write_bytes(b"\x89PNG")
    images = ImageRegistry()
    ch = Chapter(
        "One", "![Map](map.png) ![Gone](gone.png) ![Web](https://x.org/a.png)", base_dir=tmp_path
    )
    out = chapter_body(ch, images=images)
    assert 'src="images/img-001.png"' in out.html
    assert "[Gone]" in out.html
    assert len(out.notes) == 2
    assert list(images.assets.values())[0].source == pic.resolve()
    preview = chapter_body(ch, preview=True)
    assert pic.resolve().as_uri() in preview.html


def test_plain_text_paragraphs_and_scene_breaks():
    ch = Chapter("One", "Line one\nline two\n\n* * *\n\n<not a tag> & more", format=TEXT)
    out = body(ch).html
    parse(out)
    assert '<p class="first">Line one line two</p>' in out
    assert "<hr/>" in out and "&lt;not a tag&gt; &amp; more" in out
