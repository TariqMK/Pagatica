"""Tests for the main window: chapters, undo, preview and the self-test."""

import subprocess
import sys

from PySide6.QtWidgets import QLabel, QToolButton

from pagatica.book import Book, Chapter
from pagatica.check import ERROR, Issue


def ids(window):
    return [c.title for c in window.book.chapters]


def test_add_remove_and_undo(window):
    window.load_book(Book(title="T", chapters=[Chapter("One", "a"), Chapter("Two", "b")]), None)
    window.select_chapter(window.book.chapters[0].id)
    window.add_chapter()
    assert ids(window) == ["One", "Chapter 3", "Two"]
    window.remove_chapter()
    assert ids(window) == ["One", "Two"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Chapter 3", "Two"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Two"]


def test_removed_chapter_comes_back_with_its_text(window):
    window.load_book(Book(chapters=[Chapter("One", "keep this text")]), None)
    window.remove_chapter()
    assert window.book.chapters == []
    window.undo_stack.undo()
    assert window.book.chapters[0].text == "keep this text"


def test_move_chapter(window):
    window.load_book(Book(chapters=[Chapter("One"), Chapter("Two"), Chapter("Three")]), None)
    window.select_chapter(window.book.chapters[2].id)
    window.move_chapter(-1)
    assert ids(window) == ["One", "Three", "Two"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Two", "Three"]


def test_editing_updates_chapter_and_preview(window, qapp):
    window.load_book(Book(chapters=[Chapter("One", "")]), None)
    window.editor.setPlainText("The *lamp* was lit.")
    window.refresh_preview()
    assert window.book.chapters[0].text == "The *lamp* was lit."
    assert window.isWindowModified()
    assert "lamp" in window.page.toPlainText()


def test_import_files_appends_in_natural_order(window, tmp_path):
    for name in ("ch10.md", "ch2.md", "notes.docx"):
        (tmp_path / name).write_text(f"# {name}\n\ntext", encoding="utf-8")
    window.load_book(Book(), None)
    window.import_files([tmp_path / "ch10.md", tmp_path / "ch2.md"])
    assert ids(window) == ["ch2.md", "ch10.md"]


def test_self_test_runs_from_source():
    result = subprocess.run(
        [sys.executable, "-m", "pagatica", "--self-test"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().splitlines()[-1] == "Pagatica v0.0.0.dev0"


def test_dragging_a_chapter_reorders_the_book(window, qapp):
    from PySide6.QtCore import QModelIndex

    window.load_book(Book(chapters=[Chapter("One"), Chapter("Two"), Chapter("Three")]), None)
    model = window.chapter_list.model()
    assert model.moveRows(QModelIndex(), 0, 1, QModelIndex(), 3)  # What a drop does
    qapp.processEvents()
    assert ids(window) == ["Two", "Three", "One"]
    window.undo_stack.undo()
    assert ids(window) == ["One", "Two", "Three"]


# ---- The four stages --------------------------------------------------------------------------


def test_stages_switch_and_formatting_is_only_for_write(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.select_chapter(window.book.chapters[0].id)
    assert window.stage == "write" and window.bold_action.isEnabled()
    for key, page in (
        ("design", window.design_page),
        ("publish", window.publish_page),
        ("write", window.write_page),
    ):
        window.set_stage(key)
        assert window.stage_stack.currentWidget() is page
        assert window.settings.stage == key
    window.set_stage("design")
    assert not window.bold_action.isEnabled()
    assert window.reader.parent() is window.design_slot
    window.set_stage("write")
    assert window.reader.parent() is window.write_slot


def test_book_details_open_the_publish_stage(window):
    window.load_book(Book(title="T", chapters=[Chapter("One")]), None)
    window.show_details()
    assert window.stage == "publish"
    assert not window.export_button.isVisible()


def test_strip_shows_position_in_words_not_pages(window):
    text = " ".join(["word"] * 300)
    window.load_book(Book(chapters=[Chapter("One", text), Chapter("Two", text)]), None)
    window.select_chapter(window.book.chapters[1].id)
    assert window.chapter_heading.text() == "Chapter 2 of 2 · Two"
    assert window.chapter_meta.text() == "300 words · about 1 min · starts at 50%"
    assert "page" not in window.chapter_meta.text()


def test_design_cards_set_the_style_and_font(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.set_stage("design")
    window.style_cards["large"].click()
    window.font_cards["literata"].click()
    assert window.book.style == "large" and window.book.font == "literata"
    assert window.style_cards["large"].isChecked()
    assert window.reader.caption.text() == "Large print · Literata"


def test_reader_device_and_text_size_are_remembered(window):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.reader.devices.buttons["phone"].click()
    window.reader.size_slider.setValue(140)
    assert window.settings.preview_device == "phone"
    assert window.settings.preview_text_size == 140
    window.refresh_preview()
    assert "21.0px" in window.page.document().defaultStyleSheet()  # 15 px x 140 %


def test_check_report_sorts_issues_and_goes_stale_after_an_edit(window):
    from pagatica.check import WARNING, Issue

    window.load_book(Book(title="T", author="A", chapters=[Chapter("One", "x")]), None)
    window.select_chapter(window.book.chapters[0].id)
    issues = [
        Issue(WARNING, "The cover is 80 × 90 px. Use at least 1600 × 2560 px so it stays sharp."),
        Issue(WARNING, "This chapter is empty.", "One"),
        Issue(WARNING, "Points to a missing file: a.png.", "chapter-001.xhtml"),
    ]
    window.on_check_finished((issues, True, "EPUBCheck 5.4.0"))
    assert window._area(issues[0]) == "cover"
    assert window._area(issues[1]) == "chapter"
    assert window._area(issues[2]) == "file"
    assert window.check_headline.text() == "Ready to export"
    assert window._check_fresh()
    window.editor.setPlainText("changed")
    assert not window._check_fresh()


def test_publish_summary(window):
    book = Book(title="Sea: a story", chapters=[Chapter("One", "![m](m.png) two words")])
    window.load_book(book, None)
    window.set_stage("publish")
    lines = [label.text() for label in window.summary_lines if label.isVisible() or label.text()]
    assert window.export_name.text() == "Sea a story.epub"
    assert lines[0] == "1 chapter · 2 words"  # The picture is not words
    assert lines[1] == "1 picture · plain cover"


def test_helpers():
    from pagatica.ui.cards import excerpt_of
    from pagatica.ui.main_window import reading_time

    assert reading_time(0) == "no reading time"
    assert reading_time(50) == "about 1 min"
    assert reading_time(2300) == "about 10 min"
    assert excerpt_of("# Title\n\nSee [the map](map.md) and **this**.") == "See the map and this."


def test_check_results_reach_the_window_on_the_main_thread(window, qapp):
    """The check runs on a worker thread; its results must be shown on the main thread."""
    import time

    from PySide6.QtCore import QThread

    window.load_book(Book(title="T", author="A", chapters=[Chapter("One", "some text")]), None)
    threads = []
    show = window.show_check_result
    window.show_check_result = lambda: (threads.append(QThread.currentThread()), show())
    window.run_check()
    deadline = time.monotonic() + 60  # The first check unpacks EPUBCheck
    while window._checking and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()
    assert threads and all(t is qapp.thread() for t in threads)
    assert window._check_fresh()


def test_opening_a_book_never_marks_it_edited(window):
    """Loading is not an edit: the window must not flip to edited and back (macOS keeps the *)."""
    flips = []
    original = window.setWindowModified
    window.setWindowModified = lambda value: (flips.append(value), original(value))
    window.load_book(Book(title="T", chapters=[Chapter("One", "a"), Chapter("Two", "b")]), None)
    assert True not in flips
    assert not window.isWindowModified()


def test_another_books_problems_are_never_shown(window, monkeypatch):
    shown = []
    monkeypatch.setattr(window, "show_check_result", lambda: shown.append(window._check))
    monkeypatch.setattr(window, "run_check", lambda: None)
    window.stage = "check"
    window.check_list.addWidget(QLabel("The book has no chapters."))
    window._checking, window._check_started_rev = True, window._rev  # The empty first book
    window.load_book(Book(title="T", chapters=[Chapter("One", "text")]), None)
    assert window.check_list.count() == 0
    window.on_check_done(([Issue(ERROR, "The book has no chapters.")], False, ""))
    assert shown == [] and not window._checking


def test_closing_always_stops_the_check(window):
    window.load_book(Book(title="T", chapters=[Chapter("One", "text")]), None)
    window.set_stage("check")
    worker = window._check_worker
    window._checking = False  # Even if the window thinks no check is running
    window.setWindowModified(False)
    window.close()
    assert worker._cancel.is_set()


def test_opening_a_book_replaces_the_last_check(window, qapp):
    import time

    from pagatica.check import WARNING, Issue

    window.set_stage("check")
    window.on_check_finished(([Issue(WARNING, "Old book")], False, ""))
    window.load_book(Book(title="T", author="A", chapters=[Chapter("One", "some text")]), None)
    assert window._check is None or window._check[0] != [Issue(WARNING, "Old book")]
    deadline = time.monotonic() + 60  # The first check unpacks EPUBCheck
    while not window._check_fresh() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert window._check_fresh()
    assert all(i.message != "Old book" for i in window._check[0])


def test_empty_book_strip_shows_only_cover_and_title(window):
    """With no chapters, the strip hides the empty card row, its rule, tiles and meta line."""
    window.load_book(Book(title="T", author="A", chapters=[]), None)
    parts = (window.strip_rule, window.chapter_list, window.strip_tiles, window.chapter_meta)
    assert all(p.isHidden() for p in parts)
    window.load_book(Book(title="T", author="A", chapters=[Chapter("One", "text")]), None)
    assert not any(p.isHidden() for p in parts)


def test_style_card_sample_clips_to_whole_lines(qapp):
    from PySide6.QtGui import QTextDocument

    from pagatica.ui.cards import _whole_lines

    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setHtml("<p>" + "word " * 400 + "</p>")
    doc.setTextWidth(200)
    doc.size()  # Lays the text out, so its lines exist
    block = doc.firstBlock()
    line = block.layout().lineAt(0).height()
    fit = _whole_lines(doc, line * 3.5)
    assert abs(fit - line * 3) < 1
    assert _whole_lines(doc, 10_000) == 10_000


def test_strip_tiles_are_labelled_and_meta_uses_the_ui_font(window):
    from PySide6.QtWidgets import QApplication

    window.load_book(Book(title="T", author="A", chapters=[Chapter("One", "text")]), None)
    assert window.add_tile.text().replace("\n", " ") == "New chapter"
    assert window.import_tile.text().replace("\n", " ") == "Import files"
    assert window.chapter_meta.font().family() == QApplication.font().family()
    calls = []
    window.add_action.triggered.connect(lambda: calls.append(1))
    window.add_tile.click()
    assert calls


def test_appearance_can_be_light_dark_or_follow_the_system(window):
    from pagatica.ui import theme

    try:
        window.appearance_actions["dark"].trigger()
        assert theme.is_dark() and theme.colors() is theme.DARK
        assert window.settings.appearance == "dark"
        window.appearance_actions["light"].trigger()
        assert not theme.is_dark() and theme.colors() is theme.LIGHT
        assert window.appearance_actions["light"].isChecked()
        window.appearance_actions["system"].trigger()
        assert window.settings.appearance == "system"
    finally:
        theme.set_appearance("system")


def test_unknown_appearance_falls_back_to_system(qapp):
    from pagatica.ui import theme

    theme.set_appearance("purple")
    assert theme.appearance() == "system"


def test_check_report_rows_use_the_ui_font(window):
    from PySide6.QtWidgets import QApplication, QLabel

    row = window._ok_row("Cover", "600 x 900 px")
    meta = [w for w in row.findChildren(QLabel) if w.text() == "600 x 900 px"]
    assert meta and meta[0].font().family() == QApplication.font().family()


def test_window_starts_with_focus_in_the_editor_not_the_version_button(window, qapp):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.show()
    qapp.processEvents()
    assert window.focusWidget() is window.editor
    window.set_stage("check")
    qapp.processEvents()
    assert window.focusWidget() is not window.version_button


def test_remember_folder_for_a_file_not_yet_written(window, tmp_path):
    window.remember_folder(tmp_path / "book.epub")
    assert window.start_folder() == str(tmp_path)
    window.remember_folder(tmp_path)
    assert window.start_folder() == str(tmp_path)


def test_subtitle_shows_on_the_typeset_cover_and_is_kept(window):
    window.load_book(Book(title="T", author="A", chapters=[Chapter("One", "text")]), None)
    before = window.big_cover.grab().toImage()
    window.subtitle_edit.setText("A novel")
    window.subtitle_edit.textEdited.emit("A novel")
    assert window.book.subtitle == "A novel" and window.isWindowModified()
    assert window.big_cover.grab().toImage() != before
    window.load_book(Book(title="Other", chapters=[Chapter("One", "text")]), None)
    assert window.subtitle_edit.text() == ""


def test_a_book_without_a_cover_picture_is_exported_with_a_plain_cover(qapp, tmp_path):
    import zipfile

    from PySide6.QtGui import QImage

    from pagatica.check import check_book
    from pagatica.ui.workers import ExportWorker

    def exported(**details):
        book = Book(chapters=[Chapter("One", "text")], **details)
        assert not any("cover" in i.message.lower() for i in check_book(book))
        out = tmp_path / "b.epub"
        assert ExportWorker(book, out).work().notes == []
        with zipfile.ZipFile(out) as zf:
            assert "OEBPS/cover.xhtml" in zf.namelist()
            assert 'name="cover" content="cover-image"' in zf.read("OEBPS/content.opf").decode()
            return QImage.fromData(zf.read("OEBPS/images/cover.png"))

    plain = exported(title="Harbour")
    assert (plain.width(), plain.height()) == (1600, 2560)
    subtitled = exported(title="Harbour", subtitle="A novel")
    full = exported(title="Harbour", subtitle="A novel", author="Ada Moss")
    assert plain != subtitled and subtitled != full
    exported(title="Extraordinarily" * 4 + " long title" * 30, subtitle="Long " * 80)


def test_plain_cover_keeps_long_words_inside(qapp):
    from PySide6.QtGui import QColor, QImage

    from pagatica.ui import plain_cover

    image = QImage.fromData(plain_cover.png(Book(title="W" * 60, author="M" * 90)))
    edges = {image.pixelColor(x, y).name() for x in (60, 1560) for y in range(0, 2560, 4)}
    assert edges == {QColor(plain_cover.COLOURS[""].cloth).name()}


def test_the_button_for_hidden_formatting_has_room_for_its_arrow(window, qapp):
    window.load_book(Book(chapters=[Chapter("One", "text")]), None)
    window.show()
    bar = window.format_bar
    more = bar.findChild(QToolButton, "qt_toolbar_ext_button")
    for look in ("light", "dark"):  # A new style must not take the room away
        window.set_appearance(look)
        window.resize(window.minimumSize())
        qapp.processEvents()
        assert more.isVisible()
        assert more.width() >= 24 and bar.rect().contains(more.geometry())
        shown = [bar.widgetForAction(a) for a in bar.actions()]
        for width in range(window.minimumWidth(), 1300, 7):
            window.resize(width, 700)
            qapp.processEvents()
            if more.isVisible():
                assert bar.rect().contains(more.geometry())
                over = [w for w in shown if w.geometry().intersects(more.geometry())]
                assert not any(w.isVisible() for w in over), width
        window.resize(window.minimumSize())
        qapp.processEvents()
        assert window.link_action in more.menu().actions()  # What is hidden is in its menu
        # The arrow itself, drawn on the plain bar
        img = more.grab().toImage()
        plain = img.pixelColor(2, 2)
        columns = [
            x
            for x in range(img.width())
            if any(
                abs(img.pixelColor(x, y).lightness() - plain.lightness()) > 60
                for y in range(img.height())
            )
        ]
        assert (columns[-1] - columns[0]) / img.devicePixelRatio() >= 8
        window.resize(1400, 800)
        qapp.processEvents()
        assert not more.isVisible()


NOTES = (
    "The lamp[^1] was lit.\n\nShe left[^2].\n\n[^1]: A **bold** note 🙂 here.\nIts second line.\n\n"
    "    Its second paragraph.\n\n[^2]: Another note."
)


def note_blocks(window):
    """The lines of the chapter that the editor shows as part of a note."""
    from pagatica.ui.widgets import NOTE

    doc = window.editor.document()
    blocks = [doc.findBlockByNumber(i) for i in range(doc.blockCount())]
    return [b.text() for b in blocks if b.userState() & NOTE]


def test_the_editor_sets_footnotes_apart_from_the_text(window, qapp):
    from pagatica import formatting
    from pagatica.ui import theme

    window.load_book(Book(chapters=[Chapter("One", NOTES)]), None)
    window.resize(1200, 800)
    window.show()
    qapp.processEvents()
    editor = window.editor
    in_notes = [
        ln for *_, a, b, _n in formatting._definitions(NOTES) for ln in NOTES[a:b].split("\n")
    ]
    assert note_blocks(window) == [ln for ln in in_notes if ln]

    # One line, in the gap between the last paragraph and the first note
    doc = editor.document()
    [y] = editor.note_lines()
    top, bottom = (
        editor.blockBoundingGeometry(doc.findBlockByNumber(n)).translated(editor.contentOffset())
        for n in (2, 4)
    )
    assert top.bottom() < y < bottom.top()

    def colours(number):
        return {
            f.format.foreground().color().name()
            for f in doc.findBlockByNumber(number).layout().formats()
        }

    assert theme.secondary_text().name() in colours(5)
    assert theme.secondary_text().name() not in colours(0)
    assert window.book.chapters[0].text == NOTES  # Only a guide: the text stays as it is
    assert not window.isWindowModified()


def test_the_footnote_line_follows_the_text(window, qapp):
    window.load_book(Book(chapters=[Chapter("One", NOTES)]), None)
    window.resize(1200, 800)
    window.show()
    editor = window.editor
    for text, lines in (
        ("Text[^1].\n\n[^1]: Note.\n\nMore text.", 2),  # A note in the middle
        ("[^1]: Only a note.", 0),
        ("No notes here.\n\n    code", 0),
        ("```\n[^1]: Not a note.\n```\n\nText.", 0),
        ("Text[^1].\n[^1]: No gap above.", 1),
    ):
        editor.setPlainText(text)
        qapp.processEvents()
        assert len(editor.note_lines()) == lines, text
    window.highlighter.enabled = False  # As in a plain text chapter
    window.highlighter.rehighlight()
    assert editor.note_lines() == []


def test_the_footnote_line_scrolls_with_the_text(window, qapp):
    text = "Line.\n\n" * 40 + "[^1]: A note.\n\n" + "[^2]: Another.\n\n" * 60
    window.load_book(Book(chapters=[Chapter("One", text)]), None)
    window.resize(1200, 800)
    window.show()
    qapp.processEvents()
    editor = window.editor
    first = editor.document().findBlockByNumber(80)
    seen = set()
    for value in range(editor.verticalScrollBar().maximum() + 1):
        editor.verticalScrollBar().setValue(value)
        top = editor.blockBoundingGeometry(first).translated(editor.contentOffset()).top()
        if 0 < top < editor.viewport().height():
            [y] = editor.note_lines()
            seen.add(round(top - y))
    assert len(seen) == 1


def contrast(a: str, b: str) -> float:
    from PySide6.QtGui import QColor

    def light(name):
        parts = [
            v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
            for v in QColor(name).getRgbF()[:3]
        ]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    low, high = sorted((light(a), light(b)))
    return (high + 0.05) / (low + 0.05)


def test_every_cover_colour_is_drawn_and_can_be_read(qapp):
    from PySide6.QtGui import QImage

    from pagatica.ui import plain_cover

    for key, look in plain_cover.COLOURS.items():
        image = QImage.fromData(plain_cover.png(Book(title="Harbour", cover_colour=key)))
        assert image.pixelColor(5, 5).name() == look.cloth
        assert contrast(look.cloth, look.ink) >= 4.5, look.name
    unknown = plain_cover.png(Book(title="Harbour", cover_colour="from a newer version"))
    assert unknown == plain_cover.png(Book(title="Harbour"))


def test_choosing_a_cover_colour(window, tmp_path):
    from PySide6.QtGui import QImage

    from pagatica.book import load_project, save_project

    window.load_book(Book(title="T", chapters=[Chapter("One", "text")]), None)
    dots = {d.key: d for d in window.cover_colour_group.buttons()}
    assert dots[""].isChecked() and not window.isWindowModified()
    before = window.big_cover.grab().toImage()
    dots["navy"].click()
    assert window.book.cover_colour == "navy" and window.isWindowModified()
    assert window.big_cover.grab().toImage() != before
    assert "Navy" in window.cover_info.text()

    path = tmp_path / "b.pagatica"
    save_project(window.book, path)
    window.load_book(Book(title="Other"), None)
    assert dots[""].isChecked()
    window.load_book(load_project(path), path)
    assert dots["navy"].isChecked() and not window.isWindowModified()

    # A cover picture has its own colours. The choice comes back when the picture goes.
    picture = QImage(1600, 2560, QImage.Format.Format_RGB32)
    picture.save(str(tmp_path / "c.png"))
    window.book.cover = tmp_path / "c.png"
    window.refresh_cover()
    assert window.cover_colours.isHidden()
    window.remove_cover()
    assert not window.cover_colours.isHidden() and dots["navy"].isChecked()


def test_a_symbol_goes_in_at_the_cursor(window, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from pagatica.symbols import GROUPS

    window.load_book(Book(chapters=[Chapter("One", "🙂 ab cd")]), None)
    window.resize(1400, 800)
    window.show()
    qapp.processEvents()
    cur = window.editor.textCursor()
    cur.setPosition(4)  # Qt counts the emoji as two
    window.editor.setTextCursor(cur)
    window.symbol_action.trigger()
    panel = window.symbol_panel
    assert panel.isVisible() and panel.name_label.text() == "Em dash"
    for _ in range(2):  # Past the second row of punctuation
        QTest.keyClick(panel.focusWidget(), Qt.Key.Key_Down)
    assert panel.name_label.text() == "Copyright"
    QTest.keyClick(panel.focusWidget(), Qt.Key.Key_Return)
    assert not panel.isVisible()
    assert window.book.chapters[0].text == "🙂 a©b cd"
    window.editor.undo()
    assert window.book.chapters[0].text == "🙂 ab cd"

    cur.select(cur.SelectionType.Document)  # It replaces what is selected
    window.editor.setTextCursor(cur)
    window.symbol_action.trigger()
    QTest.mouseClick(panel.buttons()[2], Qt.MouseButton.LeftButton)
    assert window.book.chapters[0].text == "…"

    window.symbol_action.trigger()  # The keys reach the last symbol, and it scrolls into view
    for _ in panel.rows:
        QTest.keyClick(panel.focusWidget(), Qt.Key.Key_Down)
    last = panel.focusWidget()
    assert last is panel.rows[-1][0]
    top = last.mapTo(panel.scroll.viewport(), last.rect().topLeft())
    assert panel.scroll.viewport().rect().contains(top)
    panel.close()
    assert len(panel.buttons()) == sum(len(group) for _, group in GROUPS)


def test_symbols_work_in_plain_text_but_not_in_automatic_pages(window):
    from pagatica.book import TEXT
    from pagatica.matter import is_automatic

    window.load_book(Book(chapters=[Chapter("One", "a", format=TEXT)]), None)
    assert window.symbol_action.isEnabled() and not window.bold_action.isEnabled()
    window.add_page("contents")
    assert is_automatic(window.chapter(window.current_id))
    assert not window.symbol_action.isEnabled()
