"""Tests for the formatting buttons' Markdown edits."""

import markdown
import pytest
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QMenu

from pagatica import formatting
from pagatica.book import Book, Chapter
from pagatica.convert import chapter_body
from pagatica.find import Query, replaced
from pagatica.formatting import (
    BOLD,
    ITALIC,
    UNDERLINE,
    Footnote,
    footnote_at,
    heading_level,
    insert_footnote,
    insert_link,
    insert_scene_break,
    remove_footnote,
    set_heading,
    toggle_emphasis,
    toggle_list,
    toggle_quote,
    update_footnote,
)
from pagatica.spelling import mistakes
from pagatica.ui import theme
from pagatica.ui.cards import excerpt_of


def test_bold_wraps_the_selection_and_toggles_off():
    e = toggle_emphasis("Hello world here", 6, 11, BOLD)
    assert (e.text, e.text[e.start : e.end]) == ("Hello **world** here", "world")
    e = toggle_emphasis(e.text, e.start, e.end, BOLD)
    assert e.text == "Hello world here"


def test_italic_on_bold_text_makes_both():
    e = toggle_emphasis("**word**", 2, 6, ITALIC)
    assert e.text == "***word***"
    assert toggle_emphasis(e.text, e.start, e.end, BOLD).text == "*word*"


def test_emphasis_takes_the_word_at_the_cursor():
    assert toggle_emphasis("say hello now", 6, 6, ITALIC).text == "say *hello* now"


def test_emphasis_with_no_word_puts_the_cursor_between_marks():
    e = toggle_emphasis("end ", 4, 4, BOLD)
    assert (e.text, e.start) == ("end ****", 6)


def test_emphasis_leaves_spaces_and_block_marks_outside():
    assert toggle_emphasis("a word ", 1, 7, BOLD).text == "a **word** "
    assert toggle_emphasis("# Title\n- one", 0, 13, ITALIC).text == "# *Title*\n- *one*"


def test_heading_sets_switches_and_toggles_off():
    e = set_heading("Para\nTitle\nmore", 7, 7, 2)
    assert e.text == "Para\n## Title\nmore"
    assert e.text[e.start] == "t"  # The cursor stays in the word
    assert set_heading("# Title", 0, 0, 3).text == "### Title"
    assert set_heading("## Title", 0, 0, 2).text == "Title"
    assert set_heading("## Title", 0, 0, 0).text == "Title"
    assert heading_level("### x") == 3 and heading_level("#x") == 0


def test_quote_keeps_a_passage_together():
    e = toggle_quote("a\n\nb", 0, 4)
    assert e.text == "> a\n>\n> b"
    assert toggle_quote(e.text, e.start, e.end).text == "a\n\nb"


def test_lists_are_set_apart_from_paragraphs():
    text = "Intro\napple\npear\nAfter"
    e = toggle_list(text, 6, 16, numbered=False)
    assert e.text == "Intro\n\n- apple\n- pear\n\nAfter"
    out = markdown.markdown(e.text, extensions=["extra", "sane_lists"])
    assert "<li>apple</li>" in out and "<p>After</p>" in out
    e = toggle_list(e.text, e.start, e.end, numbered=True)
    assert "1. apple\n2. pear" in e.text
    assert (
        toggle_list(e.text, e.start, e.end, numbered=True).text == "Intro\n\napple\npear\n\nAfter"
    )


def test_scene_break_and_link():
    e = insert_scene_break("one\ntwo", 1, 1)
    assert e.text == "one\n\n* * *\n\ntwo" and e.text[e.start :] == "two"
    assert insert_link("see here now", 4, 8, "https://x.org").text == (
        "see [here](https://x.org) now"
    )
    assert insert_link("go ", 3, 3, "https://x.org").text == "go [https://x.org](https://x.org)"


def test_footnote_goes_after_the_word_with_its_note_at_the_end():
    e = insert_footnote("The lamp went out.\n\nNext.\n", 6, 6, "It was empty.")
    assert e.text == "The lamp[^1] went out.\n\nNext.\n\n[^1]: It was empty.\n"
    assert e.text[: e.end] == "The lamp[^1]"
    # The selection's trailing space stays after the number, and the next free number is used.
    e = insert_footnote(e.text, 0, 4, "One\n\nTwo")
    assert e.text.startswith("The[^2] lamp[^1]")
    assert e.text.endswith("[^1]: It was empty.\n\n[^2]: One\n\n    Two\n")


def test_footnote_keeps_a_heading_and_ignores_an_empty_note():
    assert insert_footnote("# Lamp", 0, 0, "x").text.startswith("# [^1]Lamp")
    assert insert_footnote("Lamp", 4, 4, " \n ").text == "Lamp"
    assert insert_footnote("", 0, 0, "x").text == "[^1]\n\n[^1]: x\n"


NOTES = """One[^1] two[^b] three[^1].

[^1]: First
wrapped

    Second *para*
[^b]: Other

    - x
    - y

After.
"""


def at(text, piece, inside=0):
    pos = text.index(piece) + inside
    return footnote_at(text, pos, pos)


def test_footnote_is_found_from_its_mark_and_from_its_note():
    first = Footnote("1", "First wrapped\n\nSecond *para*", 2)
    for piece in ("[^1] two", "^1] two", " two", "First", "Second"):
        assert at(NOTES, piece) == first
    assert at(NOTES, "- y") == Footnote("b", "Other\n\n- x\n- y", 1)
    assert at(NOTES, "After") is None and at(NOTES, "One", 1) is None
    assert footnote_at(NOTES, 0, 10) is None  # More than the mark is selected
    assert at("Lost[^9]", "9") == Footnote("9", "", 1)


def test_footnote_update_changes_only_its_own_note():
    e = update_footnote(NOTES, 4, 4, "1", "New\n*Two*")
    assert e.text == NOTES.replace("First\nwrapped\n\n    Second *para*", "New\n\n    *Two*")
    assert e.start == 4
    same = at(NOTES, "Other")
    assert update_footnote(NOTES, 0, 0, "b", same.note).text == NOTES
    assert update_footnote("Lost[^9]", 5, 5, "9", "Found").text == "Lost[^9]\n\n[^9]: Found\n"


def test_footnote_remove_takes_out_the_note_and_every_mark():
    e = remove_footnote(NOTES, 7, 7, "1")
    assert e.text == "One two[^b] three.\n\n[^b]: Other\n\n    - x\n    - y\n\nAfter.\n"
    assert e.text[: e.start] == "One"
    e = remove_footnote(NOTES, NOTES.index("- x"), NOTES.index("- x"), "b")
    # What follows must not join the note above.
    assert e.text.endswith("    Second *para*\n\nAfter.\n")
    assert "[^b]" not in e.text


def test_footnote_insert_then_remove_gives_the_text_back():
    for text in ("The lamp.\n", "The lamp.\n\n[^x]: Old\n"):
        e = insert_footnote(text, 5, 5, "One\nTwo")
        assert remove_footnote(e.text, e.start, e.end, "1").text == text


def test_footnote_button_adds_edits_and_removes(window, monkeypatch):
    window.load_book(Book(chapters=[Chapter("One", "Hi 😀 there")]), None)
    chapter = window.book.chapters[0]
    window.select_chapter(chapter.id)
    window._put_cursor(11)

    def answer(press, note=None):
        def run(dialog):
            seen.append((dialog.windowTitle(), dialog.note()))
            if note is not None:
                dialog.field.setPlainText(note)
            {"save": dialog.save_button.click, "remove": lambda: dialog.remove_button.click(),
             "cancel": dialog.reject}[press]()  # fmt: skip
            return dialog.result()

        seen = []
        monkeypatch.setattr("pagatica.ui.main_window.FootnoteDialog.exec", run)
        window.footnote_action.trigger()
        return seen[0]

    answer("cancel", "A note")
    answer("save", "  ")  # The button is off without a note
    assert chapter.text == "Hi 😀 there"
    assert answer("save", "A note") == ("Insert Footnote", "")
    added = "Hi 😀 there[^1]\n\n[^1]: A note\n"
    assert chapter.text == added
    assert answer("save", "Better") == ("Edit Footnote", "A note")
    assert chapter.text == added.replace("A note", "Better")
    assert answer("remove") == ("Edit Footnote", "Better")
    assert chapter.text == "Hi 😀 there\n"
    window.editor.undo()
    window.editor.undo()
    assert chapter.text == added


def test_footnote_bar_and_menu_follow_the_cursor(window, monkeypatch):
    text = "One[^1] two[^1].\n\n[^1]: A note"
    window.load_book(Book(chapters=[Chapter("One", text), Chapter("Two", text, "text")]), None)
    chapter, plain = window.book.chapters
    window.select_chapter(chapter.id)
    bar = window.footnote_bar

    def menu(pos):
        m, cur = QMenu(), window.editor.textCursor()
        m.addAction("Paste")
        cur.setPosition(pos)
        window.editor.menu_opening.emit(m, cur)
        return m

    window._put_cursor(0)
    assert bar.isHidden()
    m = menu(0)
    assert [a.text() for a in m.actions()] == ["Paste"]
    window._put_cursor(5)
    assert not bar.isHidden() and bar.name.text() == "Footnote, used 2 times"
    assert bar.note.toolTip() == "A note"

    def change(dialog):
        dialog.field.setPlainText("Better")
        dialog.save_button.click()
        return dialog.result()

    monkeypatch.setattr("pagatica.ui.main_window.FootnoteDialog.exec", change)
    bar.edit.click()
    assert chapter.text == text.replace("A note", "Better") and bar.note.toolTip() == "Better"

    window._put_cursor(0)
    m = menu(text.index("A note"))
    assert [a.text() for a in m.actions()] == ["Edit Footnote…", "Remove Footnote", "", "Paste"]
    m.actions()[1].trigger()
    assert chapter.text.rstrip() == "One two." and bar.isHidden()
    window.editor.undo()
    window._put_cursor(5)
    bar.remove.click()
    assert chapter.text.rstrip() == "One two." and bar.isHidden()

    window.editor.undo()
    window._put_cursor(5)
    window.select_chapter(plain.id)
    window._put_cursor(5)
    m = menu(5)
    assert bar.isHidden() and len(m.actions()) == 1


def test_footnote_number_in_the_preview_leads_to_the_note_and_back(window):
    text = "Start[^1]\n\n" + "Line.\n\n" * 150 + "[^1]: A note"
    window.load_book(Book(chapters=[Chapter("One", text)]), None)
    window.select_chapter(window.book.chapters[0].id)
    window.show()
    window.refresh_preview()
    bar = window.page.verticalScrollBar()
    bar.setValue(0)
    window.page.anchorClicked.emit(QUrl("#fn-1"))
    assert bar.value() > bar.maximum() * 0.8
    window.page.anchorClicked.emit(QUrl("#fnref-1"))
    assert bar.value() < bar.maximum() * 0.2


def test_format_buttons_edit_the_open_chapter(window):
    window.load_book(Book(chapters=[Chapter("One", "Hi 😀 there")]), None)
    window.select_chapter(window.book.chapters[0].id)
    cur = window.editor.textCursor()
    cur.setPosition(6)  # After the emoji, which Qt counts as two units
    window.editor.setTextCursor(cur)
    window.bold_action.trigger()
    assert window.book.chapters[0].text == "Hi 😀 **there**"
    window.heading_actions[1].trigger()
    assert window.book.chapters[0].text == "# Hi 😀 **there**"
    assert window.heading_button.text() == "Heading 1"
    window.editor.undo()
    assert window.book.chapters[0].text == "Hi 😀 **there**"


@pytest.mark.parametrize(
    "text, start, end, result",
    [
        ("say hello now", 6, 6, "say <u>hello</u> now"),  # The word at the cursor
        ("say <u>hello</u> now", 9, 9, "say hello now"),
        ("a <u>big red</u> bus", 9, 12, "a big red bus"),  # Part of an underline
        ("<u>a</u> and <u>b</u>", 0, 21, "<u>a and b</u>"),
        ("a <u></u>", 5, 5, "a "),
        ("**word**", 2, 6, "**<u>word</u>**"),
        ("# Title\n- one", 0, 13, "# <u>Title</u>\n- <u>one</u>"),
    ],
)
def test_underline_turns_on_and_off(text, start, end, result):
    assert toggle_emphasis(text, start, end, UNDERLINE).text == result


def test_underline_with_nothing_to_wrap_puts_the_cursor_inside():
    e = toggle_emphasis("end ", 4, 4, UNDERLINE)
    assert (e.text, e.start, e.end) == ("end <u></u>", 7, 7)


@pytest.mark.parametrize("first, second", [(BOLD, UNDERLINE), (UNDERLINE, BOLD)])
def test_bold_and_underline_come_off_in_either_order(first, second):
    e = toggle_emphasis("a word here", 2, 6, first)
    both = toggle_emphasis(e.text, e.start, e.end, second)
    assert "<strong>" in markdown.markdown(both.text) and "<u>" in both.text
    for kinds in ((BOLD, UNDERLINE), (UNDERLINE, BOLD)):
        e = both
        for kind in kinds:
            e = toggle_emphasis(e.text, e.start, e.end, kind)
        assert e.text == "a word here" and e.text[e.start : e.end] == "word"


def test_underline_button_shows_in_the_editor_and_the_book(window):
    window.load_book(Book(chapters=[Chapter("One", "😀 **there**")]), None)
    chapter = window.book.chapters[0]
    window.select_chapter(chapter.id)
    cur = window.editor.textCursor()
    cur.setPosition(7)
    window.editor.setTextCursor(cur)
    window.underline_action.trigger()
    assert chapter.text == "😀 **<u>there</u>**"
    assert "<strong><u>there</u></strong>" in chapter_body(chapter).html
    formats = window.editor.document().begin().layout().formats()
    lined = [r for r in formats if r.format.fontUnderline()]
    assert sum(r.length for r in lined) == len("there")
    assert all(r.format.fontWeight() == QFont.Weight.DemiBold for r in lined)


def test_a_chapter_card_leaves_out_underline_tags():
    assert excerpt_of("<u>One</u> and **<u>two</u>**") == "One and two"


def test_an_underlined_paragraph_keeps_its_place_in_the_preview():
    assert "\ue0000+\ue001" in chapter_body(Chapter("One", "<u>All</u>"), preview=True).html


def test_format_buttons_are_off_for_plain_text(window):
    window.load_book(Book(chapters=[Chapter("One", "x", format="text")]), None)
    window.select_chapter(window.book.chapters[0].id)
    assert not window.bold_action.isEnabled()
    window.show_details()
    assert not window.italic_action.isEnabled()


def test_footnote_marks_are_small_and_gold_in_markdown_only(window):
    text = "Hi 😀 there[^12]\n\n# Head[^2]\n\n```\ncode[^3]\n```"
    plain = Chapter("Two", text, "text")
    window.load_book(Book(chapters=[Chapter("One", text), plain]), None)
    window.select_chapter(window.book.chapters[0].id)
    gold = QColor(theme.colors().accent_ink)

    def raised():
        """The text of each raised part, and whether it is gold."""
        out = []
        block = window.editor.document().begin()
        while block.isValid():
            units = block.text().encode("utf-16-le")
            for r in block.layout().formats():
                if r.format.verticalAlignment() == r.format.VerticalAlignment.AlignSuperScript:
                    part = units[r.start * 2 : (r.start + r.length) * 2].decode("utf-16-le")
                    out.append((part, r.format.foreground().color() == gold))
            block = block.next()
        return out

    assert raised() == [
        ("[^", False), ("12", True), ("]", False), ("[^", False), ("2", True), ("]", False)
    ]  # fmt: skip
    window.select_chapter(plain.id)
    assert raised() == []


def test_an_emoji_does_not_shift_the_editor_styles(window):
    lines = ["😀 a **bold** b", "😀 a *slant* b", "😀 a [link](x.md) b", "# Head 😀 end", "> 😀 q"]
    window.load_book(Book(chapters=[Chapter("One", "\n".join(lines))]), None)
    window.select_chapter(window.book.chapters[0].id)
    muted = theme.markup_color()

    def styled(number, test):
        block = window.editor.document().findBlockByNumber(number)
        units = block.text().encode("utf-16-le")
        return "".join(
            units[r.start * 2 : (r.start + r.length) * 2].decode("utf-16-le", "replace")
            for r in block.layout().formats()
            if test(r.format)
        )

    def faded(f):
        return f.foreground().color() == muted

    assert styled(0, lambda f: f.fontWeight() == QFont.Weight.DemiBold) == "bold"
    assert styled(0, faded) == "****"
    assert styled(1, lambda f: f.fontItalic()) == "slant"
    assert styled(2, faded) == "[link](x.md)"
    assert styled(3, lambda f: f.fontWeight() == QFont.Weight.DemiBold) == lines[3]
    assert styled(4, faded) == "> "


# ---- Alignment ----------------------------------------------------------------------------------


def align(text, picked, side):
    start = text.index(picked)
    edit = formatting.set_alignment(text, start, start + len(picked), side)
    kept = formatting.ALIGN_LINE.sub("", edit.text[edit.start : edit.end]).replace("\n", "")
    assert kept == formatting.ALIGN_LINE.sub("", picked).replace("\n", "")  # Still selected
    return edit.text


def test_alignment_goes_on_a_line_above_the_paragraph():
    text = "One.\n\nTwo words\nhere.\n\nThree."
    centred = align(text, "words", "center")
    assert centred == "One.\n\n{: .center}\nTwo words\nhere.\n\nThree."
    right = align(centred, "words", "right")
    assert right == centred.replace("center", "right")
    assert align(right, "words", "right") == text  # The same side again takes it off


def test_alignment_covers_every_selected_paragraph():
    text = "# Head\nOne.\n\n> Two\n\n- a\n\n- b\n\nLast."
    got = align(text, "Head\nOne.\n\n> Two\n\n- a\n\n- b", "right")
    m = "{: .right}\n"
    assert got == f"{m}# Head\n{m}One.\n\n{m}> Two\n\n{m}- a\n\n- b\n\nLast."
    assert formatting.alignment(got, 0, got.index("\n\nLast")) == "right"
    assert formatting.alignment(got, 0, len(got)) == ""  # Not all the same
    assert align(got, "Head\n" + m + "One.", "right").startswith("# Head\nOne.\n\n" + m)


@pytest.mark.parametrize(
    "text",
    ["```\ncode\n\nmore\n```", "* * *", "![x](a.png){.picture .left}", "| a | b |", "[^1]: Note."],
)
def test_alignment_leaves_other_blocks_alone(text):
    assert formatting.set_alignment(text, 3, 3, "center").text == text


def test_a_paragraph_that_starts_with_a_styled_word_can_be_aligned():
    assert align("<u>One</u> two.", "two", "center") == "{: .center}\n<u>One</u> two."
    assert formatting.set_alignment("<div>x</div>", 6, 6, "center").text == "<div>x</div>"


def test_alignment_on_an_empty_line_waits_for_the_text():
    edit = formatting.set_alignment("One.\n", 5, 5, "center")
    assert edit.text == "One.\n\n{: .center}\n" and edit.start == len(edit.text)
    assert formatting.alignment(edit.text, edit.start, edit.end) == "center"
    again = formatting.set_alignment(edit.text, edit.start, edit.end, "center")
    assert again.text == "One.\n\n"


def test_other_buttons_keep_the_alignment():
    text = "{: .center}\nOne\n\n{: .right}\nTwo"
    end = len(text)
    assert formatting.set_heading(text, 0, end, 2).text == text.replace("One", "## One").replace(
        "Two", "## Two"
    )
    assert (
        "\n**One**\n\n{: .right}\n**Two**" in formatting.toggle_emphasis(text, 0, end, "bold").text
    )
    assert formatting.toggle_quote(text, 15, 15).text.startswith("{: .center}\n> One\n")
    assert formatting.toggle_list(text, 15, 15, False).text.startswith("{: .center}\n- One\n")
    for at in (3, 13):
        got = formatting.insert_scene_break(text, at, at).text
        assert got.startswith("{: .center}\nOne\n\n* * *\n\n")
    assert formatting.toggle_emphasis(text, 6, 6, "bold").text == text
    assert formatting.toggle_list(text, 6, 6, True).text == text


def test_align_buttons_follow_the_cursor_and_undo(window):
    window.load_book(Book(chapters=[Chapter("One", "😀 First.\n\nSecond.")]), None)
    window.select_chapter(window.book.chapters[0].id)
    actions = window.align_actions
    cursor = window.editor.textCursor()
    cursor.setPosition(len("xx First.\n\nSec"))
    window.editor.setTextCursor(cursor)
    actions["center"].trigger()
    assert window.editor.toPlainText() == "😀 First.\n\n{: .center}\nSecond."
    assert [k for k, a in actions.items() if a.isChecked()] == ["center"]
    window.editor.moveCursor(cursor.MoveOperation.Start)
    assert not any(a.isChecked() for a in actions.values())
    window.editor.undo()
    assert window.editor.toPlainText() == "😀 First.\n\nSecond."


def test_preview_shows_the_alignment_over_the_books_own(window):
    text = "Plain.\n\n{: .left}\nLeft.\n\n{: .center}\nMiddle.\n\n{: .right}\n## Right\n"
    book = Book(chapters=[Chapter("One", text)], layout={"align": "justify"})
    window.load_book(book, None)
    window.select_chapter(window.book.chapters[0].id)
    window.refresh_preview()
    found = {}
    block = window.page.document().begin()
    while block.isValid():
        found[block.text().strip()] = (
            block.blockFormat().alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        )
        block = block.next()
    side = Qt.AlignmentFlag
    assert found["Plain."] == side.AlignJustify
    assert found["Left."] == side.AlignLeft
    assert found["Middle."] == side.AlignHCenter
    assert found["Right"] == side.AlignRight


def test_an_alignment_line_is_not_prose():
    ch = Chapter("One", "{: .center}\nThe center.")
    assert ch.word_count() == 2
    assert replaced(ch, Query("center"), "middle") == ("{: .center}\nThe middle.", 1)
    assert mistakes("{: .center}", lambda _w: False) == []
    assert excerpt_of(ch.text) == "The center."
