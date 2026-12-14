"""Tests for the formatting buttons' Markdown edits."""

import markdown

from pagatica.book import Book, Chapter
from pagatica.formatting import (
    BOLD,
    ITALIC,
    heading_level,
    insert_link,
    insert_scene_break,
    set_heading,
    toggle_emphasis,
    toggle_list,
    toggle_quote,
)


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


def test_format_buttons_are_off_for_plain_text(window):
    window.load_book(Book(chapters=[Chapter("One", "x", format="text")]), None)
    window.select_chapter(window.book.chapters[0].id)
    assert not window.bold_action.isEnabled()
    window.show_details()
    assert not window.italic_action.isEnabled()
