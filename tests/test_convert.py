"""Tests for turning chapters into well-formed XHTML."""

from xml.etree import ElementTree as ET

import pytest

from pagatica.book import TEXT, Chapter
from pagatica.convert import ImageRegistry, chapter_body
from pagatica.styles import epub_css, preview_css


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


def test_footnotes_end_the_chapter_with_links_back_and_no_pop_up_tags():
    md = "A[^b] c[^a] d[^b]\n\n[^a]: Last\n\n[^b]: First\n\n    - item\n\n* * *\n\nEnd"
    out = body(Chapter("One", md))
    root = parse(out.html)
    x = "{http://www.w3.org/1999/xhtml}"
    refs = [a for a in root.iter(x + "a") if a.get("class") == "footnote-ref"]
    assert [(a.text, a.get("href")) for a in refs] == [
        ("1", "#fn-b"), ("2", "#fn-a"), ("1", "#fn-b")
    ]  # fmt: skip
    assert root[-1].tag == x + "section" and root[-1].get("class") == "notes"
    notes = list(root[-1])
    assert [n.get("id") for n in notes] == ["fn-b", "fn-a"]
    assert "".join(notes[0].itertext()).split()[:3] == ["1.", "First", "item"]
    ids = {e.get("id") for e in root.iter()}
    back = [[a.get("href")[1:] for a in n.iter(x + "a")] for n in notes]
    assert [len(b) for b in back] == [2, 1] and {i for b in back for i in b} <= ids
    labels = [[a.text.lstrip("\u21a9\ufe0e") for a in n.iter(x + "a")] for n in notes]
    assert labels == [["1", "2"], [""]]  # Numbered only when the note is used more than once
    assert not any(tag in out.html for tag in ("epub:type", "role=", "<aside"))
    assert out.html.count("<hr/>") == 1  # Only the scene break
    assert out.notes == []


def test_footnote_without_a_number_in_the_text_is_kept_and_reported():
    out = body(Chapter("One", "Text\n\n[^1]: Note"))
    assert "Note" in out.html and "#fnref-1" not in out.html
    assert out.notes == ["Footnote [^1] has no number in the text."]


def test_footnote_line_in_the_preview_is_not_a_scene_break():
    out = body(Chapter("One", "Text[^1]\n\n[^1]: Note"), preview=True).html
    assert "<hr/>" not in out and '<a name="fn-1">' in out and "<section" not in out


def test_notes_are_indented_from_the_side_where_lines_start():
    for rtl, side in ((False, "left"), (True, "right")):
        assert f"div.note {{ padding-{side}:" in epub_css("classic", rtl=rtl)
        assert f"div.note {{ margin-{side}:" in preview_css("classic", "Georgia", 15, rtl=rtl)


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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("{: .center}\nOne.\n\nTwo.", '<p class="align-center first">One.</p>\n<p>Two.</p>'),
        ("{: .centre}\n\nOne.", '<p class="align-center first">One.</p>'),
        ("{: .right}\n## H\nText", '<h2 class="align-right">H</h2>\n<p class="first">Text</p>'),
        ("One.\n{: .left}\nTwo.", '<p class="first">One.</p>\n<p class="align-left">Two.</p>'),
        ("{: .left}\n{: .right}\nOne.", '<p class="align-right first">One.</p>'),
        ("{: .right}\n```\ncode\n```", "<pre><code>code\n</code></pre>"),
        ("One.\n\n{: .right}", '<p class="first">One.</p>'),
        ("```\n{: .right}\nx\n```", "<pre><code>{: .right}\nx\n</code></pre>"),
    ],
)
def test_alignment(text, expected):
    assert chapter_body(Chapter("", text)).html == expected
    assert chapter_body(Chapter("", text), preview=True).html.count("align-") == expected.count(
        "align-"
    )


def test_alignment_reaches_the_text_of_quotes_and_lists():
    quote = chapter_body(Chapter("", "{: .center}\n> a\n>\n> b\n\nc")).html
    assert quote.count("align-center") == 2 and "<p>c</p>" in quote
    items = chapter_body(Chapter("", "{: .right}\n- a\n\n- b\n\nc")).html
    assert items.count('<li class="align-right">') == 2 and "data-align" not in items
