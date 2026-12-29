"""Tests for the layout choices in Design: the book's stylesheet, projects and the preview."""

import zipfile

import pytest
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QTextDocument, QTextFormat
from PySide6.QtWidgets import QScrollArea

from pagatica import epubcheck
from pagatica.book import Book, Chapter, load_project, save_project
from pagatica.check import check_epub
from pagatica.epub import write_epub
from pagatica.styles import (
    LAYOUT,
    PREVIEW_MARGINS,
    SCENE_BREAKS,
    SCENE_TEXT,
    STYLES,
    clean_layout,
    epub_css,
    layout_steps,
)
from pagatica.ui import theme

ADJUSTED = {
    "gap": "large",
    "indent": "none",
    "line": "loose",
    "align": "justify",
    "hyphens": "on",
    "margins": "wide",
    "heading_size": "large",
    "heading_align": "left",
    "heading_space": "small",
    "scene": "diamond",
}


def test_every_style_has_a_known_step_for_every_choice():
    for style in STYLES.values():
        assert clean_layout(style.steps()) == style.steps()
        assert set(style.steps()) == set(LAYOUT)
    assert set(PREVIEW_MARGINS) == set(LAYOUT["margins"])


def test_a_book_without_choices_keeps_the_styles_own_layout():
    classic, modern = epub_css("classic"), epub_css("modern")
    assert "p { margin: 0; text-indent: 1.4em; }" in classic
    assert "line-height: 1.5; margin: 0 5%;" in classic
    assert "h1 { font-size: 1.6em; margin: 2.5em 0 1.5em 0; text-align: center; }" in classic
    assert "p { margin: 0 0 0.9em 0; text-indent: 0; }" in modern
    assert "line-height: 1.6;" in modern  # Its own value, not the nearest step's
    for css in (classic, modern):
        assert "hyphens" not in css and "justify" not in css
    for key, style in STYLES.items():
        assert epub_css(key, layout=style.steps()) == epub_css(key)


def test_choices_reach_the_stylesheet():
    css = epub_css("classic", layout=ADJUSTED)
    assert "p { margin: 0 0 1.5em 0; text-indent: 0; }" in css
    assert "line-height: 1.9; margin: 0 10%;" in css
    assert "h1 { font-size: 2em; margin: 1.25em 0 0.75em 0; text-align: left; }" in css
    assert "p, li { text-align: justify; }" in css
    assert "; hyphens: auto; }" in css
    # Title pages stay centred.
    assert (
        "section.centred h1, section.centred p, section.centred li { text-align: center; }" in css
    )


def test_a_gap_and_an_indent_can_be_used_together():
    css = epub_css("classic", layout={"gap": "small"})
    assert "p { margin: 0 0 0.5em 0; text-indent: 1.4em; }" in css


def test_left_means_right_in_a_right_to_left_book():
    css = epub_css("classic", layout={"align": "left", "heading_align": "left"}, rtl=True)
    assert "p, li { text-align: right; }" in css
    assert "1.5em 0; text-align: right; }" in css


@pytest.mark.parametrize("bad", [None, [], "x", {"gap": 3}, {"gap": "huge"}, {"other": "none"}])
def test_unknown_choices_are_left_out(bad):
    assert clean_layout(bad) == {}


def test_choices_are_saved_in_the_project(tmp_path):
    path = tmp_path / "book.pagatica"
    save_project(Book(title="T", layout=ADJUSTED), path)
    assert load_project(path).layout == ADJUSTED


@pytest.mark.parametrize("language", ["en", "ar"])
def test_adjusted_book_passes_the_checks(tmp_path, language):
    book = Book(title="T", author="A", language=language, layout=ADJUSTED)
    book.chapters = [
        Chapter("Title", "# T\n\nA", kind="title"),
        Chapter("One", "Text.\n\n- A list\n\n> A quote"),
    ]
    out = tmp_path / "book.epub"
    write_epub(book, out)
    assert check_epub(out) == []
    with zipfile.ZipFile(out) as zf:
        side = "right" if language == "ar" else "left"
        assert f"0.75em 0; text-align: {side};" in zf.read("OEBPS/style.css").decode()
    if epubcheck.available():
        assert epubcheck.run(out)[1] == []


def test_controls_change_the_book_and_reset(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.set_stage("design")
    controls = window.layout_controls
    assert set(controls) == set(LAYOUT)
    assert controls["gap"].buttons["none"].isChecked()
    assert not window.reset_layout_button.isEnabled()
    controls["gap"].buttons["large"].click()
    assert window.book.layout == {"gap": "large"}
    assert window.isWindowModified()
    assert window.reader.caption.text() == "Classic, adjusted · Reader's default"
    window.style_cards["modern"].click()  # The choice stays, the rest follows the new style
    assert layout_steps("modern", window.book.layout)["gap"] == "large"
    assert controls["indent"].buttons["none"].isChecked()
    window.reset_layout_button.click()
    assert window.book.layout == {}
    assert controls["gap"].buttons["medium"].isChecked()


def test_going_back_to_the_styles_step_stores_nothing(window):
    window.load_book(Book(layout={"line": "loose"}, chapters=[Chapter("One", "text")]), None)
    window.set_stage("design")
    window.layout_controls["line"].buttons["normal"].click()
    assert window.book.layout == {}


def blocks(window):
    block = window.page.document().begin()
    while block.isValid():
        if block.text().strip():
            yield block
        block = block.next()


def heading_px(window):
    fmt = next(blocks(window)).begin().fragment().charFormat()
    return fmt.property(QTextFormat.Property.FontPixelSize)


def test_preview_shows_the_choices(window):
    window.load_book(Book(chapters=[Chapter("One", "First.\n\nSecond.\n\n* * *\n\nThird.")]), None)
    window.set_stage("design")
    medium = heading_px(window)
    plain = list(blocks(window))[2].blockFormat()
    assert plain.bottomMargin() == 0 and plain.textIndent() > 0
    for choice, step in ADJUSTED.items():
        window.layout_controls[choice].buttons[step].click()
    assert heading_px(window) > medium
    heading, _first, second, scene, _third = (b.blockFormat() for b in blocks(window))
    assert heading.alignment() & Qt.AlignmentFlag.AlignLeft
    assert second.alignment() == Qt.AlignmentFlag.AlignJustify
    assert second.bottomMargin() > 0 and second.textIndent() == 0
    assert scene.alignment() & Qt.AlignmentFlag.AlignHCenter  # A scene break stays centred


def test_preview_margins_follow_the_device(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.set_stage("design")
    margin = window.page.document().documentMargin
    for device, own in (("phone", 16), ("tablet", 30), ("ereader", 22)):
        window.reader.devices.buttons[device].click()
        assert margin() == own  # As before there were layout choices
    window.layout_controls["margins"].buttons["wide"].click()
    assert margin() == 22 * PREVIEW_MARGINS["wide"]
    window.reader.devices.buttons["phone"].click()
    assert margin() == 16 * PREVIEW_MARGINS["wide"]


def test_phone_screen_is_round_like_its_body(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.set_stage("design")
    window.reader.devices.buttons["phone"].click()
    frame = window.reader.frame
    image = frame.grab().toImage()
    scale = image.devicePixelRatio()
    colours = theme.colors()

    def colour(x, y):
        return image.pixelColor(round(x * scale), round(y * scale)).name()

    screen = frame.screen_rect
    for inset, covered in ((6, True), (1, False)):  # In the bezel, then outside the round body
        for x in (screen.left() + inset, screen.right() - inset):
            for y in (screen.top() + inset, screen.bottom() - inset):
                assert (colour(x, y) == colours.bezel) == covered
    assert colour(screen.left() + 4, screen.center().y()) == colours.paper


def test_title_page_stays_centred_in_the_preview(window):
    page = Chapter("Title", "# The Book\n\nA. Writer", kind="title")
    window.load_book(Book(layout=ADJUSTED, chapters=[page]), None)
    window.set_stage("design")
    assert all(b.blockFormat().alignment() & Qt.AlignmentFlag.AlignHCenter for b in blocks(window))


@pytest.mark.parametrize("scene", SCENE_BREAKS)
def test_each_scene_break_reaches_the_book(tmp_path, scene):
    book = Book(title="T", author="A", layout={"scene": scene})
    book.chapters = [Chapter("One", "Before.\n\n* * *\n\nAfter.")]
    out = tmp_path / "book.epub"
    write_epub(book, out)
    assert check_epub(out) == []
    with zipfile.ZipFile(out) as zf:
        css = zf.read("OEBPS/style.css").decode()
    assert [k for k, (_label, rule) in SCENE_BREAKS.items() if rule in css] == [scene]
    if epubcheck.available():
        assert epubcheck.run(out)[1] == []


def test_preview_draws_each_scene_break(window):
    window.load_book(Book(chapters=[Chapter("One", "Before.\n\n* * *\n\nAfter.")]), None)
    window.set_stage("design")
    seen = []
    for scene in SCENE_BREAKS:
        window.layout_controls["scene"].buttons[scene].click()
        mark = list(blocks(window))[2]
        assert mark.blockFormat().alignment() & Qt.AlignmentFlag.AlignHCenter
        assert mark.blockFormat().topMargin() == mark.blockFormat().bottomMargin() > 15
        if scene in SCENE_TEXT:
            assert mark.text() == SCENE_TEXT[scene]
            continue
        name = mark.begin().fragment().charFormat().toImageFormat().name()
        image = window.page.document().resource(
            QTextDocument.ResourceType.ImageResource, QUrl(name)
        )
        assert any(
            image.pixelColor(x, y).alpha()
            for x in range(image.width())
            for y in range(image.height())
        )
        assert image not in seen
        seen.append(image)
    assert len(seen) == len(SCENE_BREAKS) - len(SCENE_TEXT)


@pytest.mark.parametrize("last", ["* * *", "    code", "- one\n- two"])
@pytest.mark.parametrize("after", ["", "\n\nAfter."])
def test_preview_shows_the_end_of_a_long_chapter(window, qapp, last, after):
    window.show()  # Only a visible page is laid out in steps
    window.set_stage("write")
    story = "The rain did not stop until the last train had gone. " * 3 + "\n\n"
    window.load_book(Book(chapters=[Chapter("One", story * 30 + last + after)]), None)
    window.refresh_preview()
    qapp.processEvents()
    shown = list(blocks(window))
    assert len(shown) > 31
    assert [b.text() for b in shown if not b.layout().lineCount()] == []


def test_design_fits_the_smallest_window(window, qapp):
    window.resize(window.minimumSize())
    window.set_stage("design")
    window.show()
    qapp.processEvents()
    area = window.layout_controls["scene"].parentWidget()
    while not isinstance(area, QScrollArea):
        area = area.parentWidget()
    assert area.horizontalScrollBar().maximum() == 0
