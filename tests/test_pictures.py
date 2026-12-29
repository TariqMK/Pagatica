"""Tests for pictures: the Markdown line, placing in the book, moving, and missing files."""

import re
import xml.etree.ElementTree as ET

import pytest
from PySide6.QtCore import QElapsedTimer, QPoint, Qt
from PySide6.QtTest import QTest

from pagatica import pictures
from pagatica.book import Book, Chapter, count_words
from pagatica.convert import ImageRegistry, chapter_body
from pagatica.pictures import CENTER, FULL, LEFT, RIGHT, Picture

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20">'
    '<rect width="40" height="20"/></svg>'
)


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "a.svg").write_text(SVG)
    (tmp_path / "my pic (1).svg").write_text(SVG)
    return tmp_path


def body(text, folder, **kw):
    kw.setdefault("images", ImageRegistry())
    out = chapter_body(Chapter("One", text, base_dir=folder), **kw)
    ET.fromstring(f"<body>{out.html}</body>")
    return out


@pytest.mark.parametrize("position", ["", LEFT, CENTER, RIGHT])
def test_markup_round_trips(position):
    pic = Picture("p/a%20b.svg", 'A [big] \\ "lamp"', 'He said "hi" & (left)', position, 35)
    if not position:
        pic = Picture("a.svg", "Lamp")
    assert pictures.parse(pictures.markup(pic)) == pic


def test_parse_ignores_other_lines():
    for line in ("text", "see ![a](a.svg) here", "[a](a.svg)", "    ![a](a.svg)"):
        assert pictures.parse(line) is None


def test_awkward_file_names_reach_the_book(folder):
    src = pictures.source_for(folder / "my pic (1).svg", folder)
    out = body(pictures.markup(Picture(src, position=CENTER)), folder)
    assert "images/img-001.svg" in out.html and not out.notes
    outside = pictures.source_for(folder / "a.svg", folder / "sub")
    assert outside == "../a.svg"


@pytest.mark.parametrize(
    "position,width,style", [(LEFT, 40, 40), (CENTER, 60, 60), (RIGHT, 25, 25), (FULL, 60, 100)]
)
def test_placed_pictures_become_figures(folder, position, width, style):
    line = pictures.markup(Picture("a.svg", "Lamp", 'The "lamp" & sea', position, width))
    html = body(f"One.\n{line}\nTwo.", folder).html
    assert f'<figure class="picture {position}" style="width: {style}%">' in html
    assert "<figcaption>The &quot;lamp&quot; &amp; sea</figcaption>" in html
    assert "data-line" not in html and "<p>Two.</p>" in html


def test_opening_picture_leaves_the_first_paragraph_unindented(folder):
    line = pictures.markup(Picture("a.svg", position=CENTER))
    html = body(f"{line}\n\n{line}\n\nText.\n\nMore.", folder).html
    assert html.count("<figure") == 2
    assert '<p class="first">Text.</p>' in html and "<p>More.</p>" in html


def test_plain_pictures_and_code_are_left_alone(folder):
    out = body("Mid ![a](a.svg) text\n\n```\n![x](gone.svg)\n\n![x](gone.svg)\n```", folder)
    assert "<figure" not in out.html and not out.notes
    assert "![x](gone.svg)\n\n![x](gone.svg)" in out.html


def test_preview_picture_links_to_its_line(folder):
    line = pictures.markup(Picture("a.svg", position=RIGHT, width=50))
    html = body(f"One.\n\n{line}", folder, preview=True, preview_width=200).html
    assert 'href="picture:2"' in html and 'width="100"' in html and "float: right" in html


def test_left_out_pictures_are_reported(folder):
    text = (
        "<svg><path/></svg>\n\n![d](data:image/png;base64,AA)\n\n![w](https://x.org/a.png)"
        "\n\n![g](gone.png)"
    )
    notes = body(text, folder).notes
    assert len(notes) == 4
    for word in ("SVG code", "embedded", "from the web", "gone.png"):
        assert any(word in n for n in notes)
    assert "gone.png" in body("![](gone.png)", folder, preview=True).html


def test_missing_finds_only_absent_files(folder):
    text = '![a](a.svg) ![b](b.svg)\n\n<img src="c.png"/>\n\n```\n![d](d.png)\n```'
    assert [name for _p, name in pictures.missing(text, folder)] == ["b.svg", "c.png"]


def test_insert_goes_after_or_before_the_paragraph():
    pic = Picture("a.svg", position=CENTER)
    line = pictures.markup(pic)
    text = "One\nstill one.\n\nTwo."
    assert pictures.insert(text, 2, [pic]).text == f"One\nstill one.\n\n{line}\n\nTwo."
    assert pictures.insert(text, 0, [pic]).text == f"{line}\n\n{text}"
    edit = pictures.insert("", 0, [pic, pic])
    assert edit.text == f"{line}\n\n{line}\n\n"
    assert pictures.picture_at(edit.text, edit.start) == pic


def test_move_there_and_back_and_never_into_code():
    line = "![a](a.svg)"
    text = f"One.\n\n```\nx\n\ny\n```\n\n{line}\n\nEnd."
    up = pictures.move(text, text.index(line), -1)
    assert up.text == f"One.\n\n{line}\n\n```\nx\n\ny\n```\n\nEnd."
    assert pictures.picture_at(up.text, up.start)
    assert pictures.move(up.text, up.start, 1).text == text
    assert not pictures.can_move(line, 0, 1)
    assert pictures.remove(text, text.index(line)).text == text.replace(line + "\n\n", "")


def test_picture_markup_is_not_counted_as_words():
    line = pictures.markup(Picture("a.svg", "Some words", "More words", LEFT))
    assert count_words(f"One two.\n\n{line}") == 2


# ---- In the window ------------------------------------------------------------------------------


def open_book(window, folder, text):
    window.load_book(Book(chapters=[Chapter("One", text, base_dir=folder)]), None)
    window.set_stage("write")


def test_insert_place_and_undo_in_the_window(window, folder):
    open_book(window, folder, "One.")
    window.place_pictures([folder / "a.svg"])
    assert not window.picture_bar.isHidden()
    placed = window.editor.toPlainText()
    window.picture_bar.sides.buttons["left"].click()
    for w in (55, 50, 45):
        window.picture_bar.size.setValue(w)
    assert ".left width=45%" in window.book.chapters[0].text
    window.editor.undo()  # The whole drag is one step
    assert ".left width=60%" in window.editor.toPlainText()
    window.editor.undo()
    assert window.editor.toPlainText() == placed
    window.picture_bar.up.click()
    assert window.editor.toPlainText().startswith("![")
    window.picture_bar.remove.click()
    assert window.editor.toPlainText() == "One."
    assert window.picture_bar.isHidden()
    assert (folder / "a.svg").is_file()


def test_typing_a_caption_keeps_the_field(window, folder, qapp):
    from PySide6.QtTest import QTest

    open_book(window, folder, "![](a.svg)")
    QTest.keyClicks(window.picture_bar.caption, 'The "lamp"')
    assert window.picture_bar.caption.text() == 'The "lamp"'
    pic = pictures.parse(window.editor.toPlainText())
    assert (pic.caption, pic.position) == ('The "lamp"', CENTER)


def test_missing_picture_warns_while_writing(window, folder):
    from pagatica.ui.cards import CHAPTER_MISSING

    open_book(window, folder, "Text.\n\n![b](b.svg)")
    assert "b.svg" in window.picture_warning.text() and not window.picture_warning.isHidden()
    assert window.chapter_list.item(0).data(CHAPTER_MISSING) == 1
    window.picture_warning.click()
    assert window.picture_bar.name.text() == "Not found: b.svg"
    (folder / "b.svg").write_text(SVG)
    window.refresh_missing_pictures()
    assert window.picture_warning.isHidden()


def test_dropped_and_pasted_pictures(window, folder, qapp):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QImage

    open_book(window, folder, "One.")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(folder / "a.svg"))])
    assert window.editor.canInsertFromMimeData(mime)
    window.editor.insertFromMimeData(mime)
    qapp.processEvents()
    assert "a.svg" in window.editor.toPlainText() and "file:" not in window.editor.toPlainText()

    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(0)
    mime = QMimeData()
    mime.setImageData(image)
    window.editor.insertFromMimeData(mime)
    qapp.processEvents()
    assert (folder / "pictures" / "pasted-1.png").is_file()
    assert "(pictures/pasted-1.png)" in window.editor.toPlainText()

    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(folder / "x.md"))])
    assert not window.editor.canInsertFromMimeData(mime)  # Left to the window, which imports it


def test_first_save_makes_addresses_relative(window, folder):
    window.load_book(Book(chapters=[Chapter("One", "One.")]), None)
    window.place_pictures([folder / "a.svg"])
    assert "file:" in window.editor.toPlainText()
    assert window._save_to(folder / "book.pagatica")
    assert re.search(r"\]\(a\.svg\)", window.editor.toPlainText())
    assert window.book.chapters[0].text == window.editor.toPlainText()
    assert not window.isWindowModified()


def test_preview_click_selects_the_picture(window, folder):
    from PySide6.QtCore import QUrl

    open_book(window, folder, "One.\n\n![](a.svg)")
    window.on_preview_link(QUrl("picture:2"))
    assert not window.picture_bar.isHidden()


def test_preview_does_not_indent_the_first_paragraph(window, folder):
    open_book(window, folder, "One.\n\nTwo.")
    block = window.page.document().firstBlock().next()
    assert (block.text(), block.blockFormat().textIndent()) == ("One.", 0)
    assert block.next().blockFormat().textIndent() > 0


# ---- Dragging in the preview --------------------------------------------------------------------


def test_marks_leave_the_text_as_it_reads(window, folder):
    text = '"Quoted *start*," she said.\n\n## A head\n\n- one\n- two\n\n'
    text += '> quote "end"\n\n* * *\n\nLast.'
    open_book(window, folder, text)
    plain = window.page.toPlainText()
    assert not pictures.MARK.search(plain) and "\ue000" not in plain
    assert "“Quoted start,” she said.\n" in plain and "quote “end”\n" in plain
    assert [line for _b, line, _s in window.page._paragraphs] == [0, 2, 4, 7, 11]


def test_place_moves_past_several_paragraphs_and_sets_the_side():
    line = pictures.markup(Picture("a.svg", position=CENTER))
    left = line.replace(".center", ".left")
    text = f"A.\n\nB.\n\nC.\n\n{line}"
    assert pictures.place(text, 6, 0, True, LEFT).text == f"A.\n\n{left}\n\nB.\n\nC."
    assert pictures.place(text, 6, 0, False, LEFT).text == f"{left}\n\nA.\n\nB.\n\nC."
    assert pictures.place(text, 6, 4, True, LEFT).text == f"A.\n\nB.\n\nC.\n\n{left}"
    first = pictures.place(text, 6, 0, False, CENTER).text
    assert pictures.place(first, 0, 6, True, CENTER).text == text


@pytest.fixture
def dragging(window, folder, qapp):
    para = "The stairs turned eleven times before they reached the glass."
    line = pictures.markup(Picture("a.svg", position=CENTER, width=40))
    open_book(window, folder, f"{para}\n\n{line}\n\n{para}\n\nEnd.")
    window.show()
    qapp.processEvents()
    window.refresh_preview()
    return window


def drag(page, start, end, escape=False):
    view, button = page.viewport(), Qt.MouseButton.LeftButton
    start, end = (QPoint(round(p[0]), round(p[1])) for p in (start, end))
    QTest.mousePress(view, button, pos=start)
    QTest.mouseMove(view, (start + end) / 2)
    QTest.mouseMove(view, end)
    page.grab()  # Draws the drag, so a fault in the drawing shows up here
    if escape:
        QTest.keyClick(page, Qt.Key.Key_Escape)
    QTest.mouseRelease(view, button, pos=end)


def test_dragging_moves_and_snaps(dragging):
    page = dragging.page
    before = dragging.editor.toPlainText()
    rect = page._shown()[0].rect
    col = page._column()
    assert abs(rect.width() - col.width() * 0.4) <= 1
    assert abs(rect.center().x() - col.center().x()) <= 2
    end_y = page._slots()[-1][0]
    drag(page, (rect.center().x(), rect.center().y()), (col.right() - 8, end_y))
    text = dragging.editor.toPlainText()
    assert text.endswith(".right width=40%}") and "End.\n\n![" in text
    dragging.editor.undo()
    assert dragging.editor.toPlainText() == before


def test_dragging_sideways_only_changes_the_side(dragging):
    page = dragging.page
    before = dragging.editor.toPlainText()
    c = page._shown()[0].rect.center()
    drag(page, (c.x(), c.y()), (page._column().left() + 5, c.y()))
    assert dragging.editor.toPlainText() == before.replace(".center", ".left")


@pytest.mark.parametrize("side", [LEFT, CENTER, RIGHT, FULL])
def test_preview_pictures_sit_where_the_outline_says(dragging, side):
    """The outline shown in a drag must match where the picture lands."""
    page = dragging.page
    dragging.picture_bar.show()
    dragging.select_picture(2)
    dragging.on_picture_changed("position", side)
    dragging.refresh_preview()
    r = page._shown()[0].rect
    want = page._placed_rect(side, r.width(), r.top(), 1)
    assert abs(r.left() - want.left()) <= 2


def test_corner_resizes_and_snaps(dragging):
    page = dragging.page
    r = page._shown()[0].rect
    # Centred, so each pixel counts twice: aim for 51% and get 50%
    grow = page._column().width() * 0.11 / 2
    drag(page, (r.right(), r.bottom()), (r.right() + grow, r.bottom() + 5))
    assert ".center width=50%" in dragging.editor.toPlainText()


def test_escape_cancels_and_a_click_selects(dragging):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    page = dragging.page
    before = dragging.editor.toPlainText()
    c = page._shown()[0].rect.center()
    drag(page, (c.x(), c.y()), (5, 5), escape=True)
    assert dragging.editor.toPlainText() == before
    c = page._shown()[0].rect.center()
    QTest.mouseClick(page.viewport(), Qt.MouseButton.LeftButton, pos=c.toPoint())
    assert not dragging.picture_bar.isHidden()
    dragging.set_stage("design")
    assert page._picture_at(c) == (None, None)


def wait(qapp, ms):
    clock = QElapsedTimer()
    clock.start()
    while clock.elapsed() < ms:
        qapp.processEvents()


def test_the_preview_shows_every_letter_after_emoji(window, folder, qapp):
    lines = ["Start 😀 plain.", "Hello 😀😀😀 there friend.", "One 😀 *two* 👩‍👩‍👧 three", "Last."]
    open_book(window, folder, "\n\n".join(lines))
    window.refresh_preview()
    wait(qapp, 100)
    shown = window.page.toPlainText().splitlines()
    assert shown[-4:] == [line.replace("*", "") for line in lines]


@pytest.fixture
def long_chapter(window, folder, qapp):
    """A chapter with a scroll bar, which comes and goes each time the page is drawn."""
    para = "The stairs turned eleven times before they reached the glass. " * 4
    line = pictures.markup(Picture("a.svg", position=CENTER, width=40))
    open_book(window, folder, "\n\n".join([para, line, *[para] * 12]))
    window.show()
    window.refresh_preview()
    wait(qapp, 700)
    assert window.page.verticalScrollBar().maximum() > 0
    return window


def test_a_long_page_is_not_drawn_again_when_nothing_changes(long_chapter, qapp, monkeypatch):
    drawn = []
    show = long_chapter.page.show_chapter
    monkeypatch.setattr(long_chapter.page, "show_chapter", lambda *a: (drawn.append(1), show(*a)))
    long_chapter.refresh_preview()
    wait(qapp, 900)
    assert len(drawn) == 1


@pytest.mark.parametrize("device", ["phone", "ereader", "tablet"])
def test_a_picture_can_be_held_before_it_is_dragged(long_chapter, qapp, device):
    page = long_chapter.page
    long_chapter.reader.set_device(device)
    long_chapter.refresh_preview()
    wait(qapp, 700)
    page.verticalScrollBar().setValue(int(page._shown()[0].rect.top()) - 60)
    c, view, left = (
        page._shown()[0].rect.center().toPoint(),
        page.viewport(),
        Qt.MouseButton.LeftButton,
    )
    QTest.mousePress(view, left, pos=c)
    wait(qapp, 400)
    end = QPoint(round(page._column().left()) + 5, c.y())
    QTest.mouseMove(view, end)
    wait(qapp, 400)
    QTest.mouseRelease(view, left, pos=end)
    assert ".left width=40%" in long_chapter.editor.toPlainText()


def test_selected_text_on_the_page_stays_selected(long_chapter, qapp):
    page = long_chapter.page
    page.verticalScrollBar().setValue(page.verticalScrollBar().maximum())
    view, left = page.viewport(), Qt.MouseButton.LeftButton
    QTest.mousePress(view, left, pos=QPoint(60, 60))
    QTest.mouseMove(view, QPoint(120, 160))
    QTest.mouseRelease(view, left, pos=QPoint(120, 160))
    chosen = page.textCursor().selectedText()
    wait(qapp, 700)
    assert chosen and page.textCursor().selectedText() == chosen


def test_pictures_still_fit_after_the_page_changes_width(long_chapter, qapp):
    long_chapter.resize(1000, 620)
    long_chapter.splitter.setSizes([700, 320])
    wait(qapp, 700)
    page = long_chapter.page
    assert abs(page._shown()[0].rect.width() - page.text_width() * 0.4) <= 1
