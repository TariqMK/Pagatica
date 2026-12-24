import pytest

from pagatica.book import TEXT, Chapter
from pagatica.find import Query, matches, replaced


def words(text, query, **kw):
    ch = Chapter("One", text, **kw)
    return [text[a:b] for a, b in matches(ch, query)]


def test_case_and_whole_words():
    text = "Cat cat concat cats"
    assert words(text, Query("cat")) == ["Cat", "cat", "cat", "cat"]
    assert words(text, Query("cat", case=True)) == ["cat", "cat", "cat"]
    assert words(text, Query("cat", words=True)) == ["Cat", "cat"]


def test_special_characters_are_plain_text():
    assert replaced(Chapter("One", "a.b axb (x)"), Query("a.b"), r"\1")[0] == r"\1 axb (x)"


def test_curly_and_straight_quotes_match():
    assert words("don’t don't", Query("don't")) == ["don’t", "don't"]


@pytest.mark.parametrize(
    "text",
    [
        "![Boat](boat.png)",
        "![Boat](<my boat.png>){.boat}",
        "[Boat](https://boat.example/boat)",
        "Boat https://boat.example",
    ],
)
def test_addresses_are_left_alone(text):
    new, n = replaced(Chapter("One", text), Query("boat"), "ship")
    assert n == 1
    assert new == text.replace("Boat", "ship")


def test_plain_text_has_no_addresses():
    assert len(words("](boat) boat", Query("boat"), format=TEXT)) == 2


def test_nothing_to_find():
    assert matches(Chapter("One", "abc"), Query("")) == []
