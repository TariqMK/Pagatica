"""Tests for chapter import, titles and .pagatica project files."""

import json
from pathlib import Path

import pytest

from pagatica.book import (
    MARKDOWN,
    TEXT,
    Book,
    Chapter,
    ProjectError,
    count_words,
    import_chapter,
    load_project,
    natural_key,
    save_project,
    split_markdown_title,
    title_from_filename,
)


@pytest.mark.parametrize(
    ("text", "title", "body"),
    [
        ("# Arrival\n\nText", "Arrival", "Text"),
        ("Arrival\n=======\n\nText", "Arrival", "Text"),
        ('---\ntitle: "Low tide"\n---\nText', "Low tide", "Text"),
        ("No heading here", None, "No heading here"),
        ("## Second level\n\nText", None, "## Second level\n\nText"),
    ],
)
def test_split_markdown_title(text, title, body):
    assert split_markdown_title(text) == (title, body)


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("01-arrival.md", "Arrival"),
        ("02 - The lamp room.txt", "The lamp room"),
        ("the_lamp_room.md", "The lamp room"),
        ("1984.txt", "1984"),
    ],
)
def test_title_from_filename(name, title):
    assert title_from_filename(Path(name)) == title


def test_natural_sort_puts_2_before_10():
    names = [Path("ch10.md"), Path("ch2.md"), Path("ch1.md")]
    assert [p.name for p in sorted(names, key=natural_key)] == ["ch1.md", "ch2.md", "ch10.md"]


def test_import_markdown_and_text(tmp_path):
    md = tmp_path / "03-low-tide.md"
    md.write_text("\ufeff# Low tide\r\n\r\nThe sea drew back.", encoding="utf-8")
    ch = import_chapter(md)
    assert (ch.title, ch.text, ch.format, ch.base_dir) == (
        "Low tide",
        "The sea drew back.",
        MARKDOWN,
        tmp_path,
    )
    txt = tmp_path / "letters.txt"
    txt.write_bytes("Caf\xe9 letters".encode("cp1252"))
    ch = import_chapter(txt)
    assert (ch.title, ch.text, ch.format) == ("Letters", "Café letters", TEXT)


def test_import_rejects_other_files(tmp_path):
    other = tmp_path / "notes.docx"
    other.write_bytes(b"PK")
    with pytest.raises(ProjectError, match="isn't a Markdown or text file"):
        import_chapter(other)


def test_count_words_ignores_markup():
    assert count_words("# Title\n\n**Bold** and *it's* [a link](x.md)") == 6


def test_count_words_ignores_underline_tags():
    assert count_words("A <u>big **red**</u> bus") == 4


def test_project_round_trip_keeps_relative_paths(tmp_path):
    (tmp_path / "pics").mkdir()
    cover = tmp_path / "pics" / "cover.jpg"
    cover.write_bytes(b"x")
    book = Book(title="T", subtitle="S", author="A", cover=cover, style="modern")
    book.chapters = [Chapter("One", "Text", base_dir=tmp_path / "pics", source_name="one.md")]
    path = tmp_path / "book.pagatica"
    save_project(book, path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["book"]["cover"] == "pics/cover.jpg"
    assert data["chapters"][0]["base_dir"] == "pics"
    loaded = load_project(path)
    assert loaded.cover == cover.resolve()
    assert loaded.chapters[0].title == "One"
    assert loaded.identifier == book.identifier
    assert loaded.style == "modern"
    assert loaded.subtitle == "S"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("not json", "damaged"),
        ('{"format": "other"}', "isn't a Pagatica project"),
        ('{"format": "pagatica-project", "version": 99}', "newer Pagatica"),
    ],
)
def test_load_project_errors_leave_file_alone(tmp_path, content, message):
    path = tmp_path / "bad.pagatica"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ProjectError, match=message):
        load_project(path)
    assert path.read_text(encoding="utf-8") == content


def test_save_failure_keeps_old_project(tmp_path, monkeypatch):
    path = tmp_path / "book.pagatica"
    save_project(Book(title="Old"), path)
    before = path.read_bytes()

    def fail(*_a, **_k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("pagatica.book.os.replace", fail)
    with pytest.raises(ProjectError, match="No space left"):
        save_project(Book(title="New"), path)
    assert path.read_bytes() == before
    assert not list(tmp_path.glob(".*.saving"))
