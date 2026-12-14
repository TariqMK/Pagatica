"""Tests for the book check that runs before export."""

import struct

from pagatica.book import Book, Chapter
from pagatica.check import ERROR, WARNING, check_book, image_size


def png(path, w, h):
    path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", w, h) + b"\x08")
    return path


def jpeg(path, w, h):
    sof = b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", h, w) + b"\x03" + b"\x00" * 9
    path.write_bytes(b"\xff\xd8\xff\xe0\x00\x04\x00\x00" + sof)
    return path


def levels(issues):
    return {(i.level, i.message.split(".")[0]) for i in issues}


def test_image_size_reads_png_and_jpeg(tmp_path):
    assert image_size(png(tmp_path / "a.png", 1600, 2560)) == (1600, 2560)
    assert image_size(jpeg(tmp_path / "a.jpg", 800, 1200)) == (800, 1200)
    (tmp_path / "x.png").write_bytes(b"nope")
    assert image_size(tmp_path / "x.png") is None


def test_empty_book_problems():
    found = levels(check_book(Book(language="english!")))
    assert (ERROR, "The book has no chapters") in found
    assert (WARNING, "The book has no title") in found
    assert any(level == ERROR and "language code" in msg for level, msg in found)


def test_small_landscape_cover_warns(tmp_path):
    book = Book(title="T", author="A", cover=png(tmp_path / "c.png", 800, 600))
    book.chapters = [Chapter("One", "Text")]
    messages = " ".join(i.message for i in check_book(book))
    assert "800 × 600 px" in messages and "landscape" in messages


def test_chapter_warnings():
    book = Book(title="T", author="A")
    book.chapters = [Chapter("Same", "x"), Chapter("Same", ""), Chapter("", "y")]
    issues = check_book(book)
    assert any("Same title as chapter 1" in i.message for i in issues)
    assert any(i.message == "This chapter is empty." for i in issues)
    assert any("no title" in i.message and i.where == "Chapter 3" for i in issues)
