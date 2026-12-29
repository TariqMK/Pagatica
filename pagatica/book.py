"""The book model, chapter import from Markdown and text files, and .pagatica project files."""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .formatting import ALIGN_LINE
from .styles import clean_layout

PROJECT_SUFFIX = ".pagatica"
PROJECT_FORMAT = "pagatica-project"
PROJECT_VERSION = 1

MARKDOWN = "markdown"
TEXT = "text"
FORMATS = (MARKDOWN, TEXT)

SECTION = "section"  # The kind of a Chapter that opens a section and holds the ones after it

MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdown", ".mkd"}
TEXT_SUFFIXES = {".txt", ".text"}
IMPORT_SUFFIXES = MARKDOWN_SUFFIXES | TEXT_SUFFIXES


class ProjectError(Exception):
    """A project or chapter file that can't be read. The message is shown to the user as is."""


def new_identifier() -> str:
    return f"urn:uuid:{uuid.uuid4()}"


@dataclass
class Chapter:
    title: str = "Untitled chapter"
    text: str = ""
    format: str = MARKDOWN
    # Folder that relative image paths in the text are resolved against.
    base_dir: Path | None = None
    # A page of front or back matter (matter.PAGES), SECTION, or empty for a chapter.
    kind: str = ""
    # Original file name, used to turn links between imported files into links between chapters.
    source_name: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def word_count(self) -> int:
        return count_words(self.text)


@dataclass
class Book:
    title: str = ""
    subtitle: str = ""
    author: str = ""
    language: str = "en"
    publisher: str = ""
    description: str = ""
    cover: Path | None = None
    cover_colour: str = ""  # A key from plain_cover.COLOURS, for a book without a cover picture
    style: str = "classic"
    font: str = ""  # A key from fonts.FONTS; empty means the reader's default
    layout: dict[str, str] = field(default_factory=dict)  # Steps from styles.LAYOUT
    identifier: str = field(default_factory=new_identifier)
    chapters: list[Chapter] = field(default_factory=list)

    def display_title(self) -> str:
        return self.title.strip() or "Untitled book"

    def word_count(self) -> int:
        return sum(ch.word_count() for ch in self.chapters)


def chapter_labels(book: Book) -> list[str]:
    """Each chapter's title, or "Chapter 3" for one without. Front and back matter don't count,
    and sections have their own numbers."""
    labels, n, sections = [], 0, 0
    for ch in book.chapters:
        n += not ch.kind
        sections += ch.kind == SECTION
        name = f"Section {sections}" if ch.kind == SECTION else f"Chapter {n}"
        labels.append(ch.title.strip() or name)
    return labels


_WORD = re.compile(r"[\w’']+", re.UNICODE)
_MD_NOISE = re.compile(
    r"!\[(?:\\.|[^\]\\])*\]\([^)]*\)(?:\{[^}\n]*\})?|\]\([^)]*\)|</?u>|[#*_`>|~-]+"
)


def count_words(text: str) -> int:
    return len(_WORD.findall(_MD_NOISE.sub(" ", ALIGN_LINE.sub("", text))))


def natural_key(path: Path) -> list:
    """Sorts 'Chapter 2' before 'Chapter 10'."""
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", path.name)]


def read_text_file(path: Path) -> str:
    """Reads UTF-8 (with or without a BOM). Falls back to Windows-1252 for older text files."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n(?:---|\.\.\.)\n", re.DOTALL)
_H1 = re.compile(r"\A\s*#\s+(.+?)\s*#*\s*(?:\n|\Z)")
_SETEXT_H1 = re.compile(r"\A\s*([^\n]+)\n=+[ \t]*(?:\n|\Z)")


def split_markdown_title(text: str) -> tuple[str | None, str]:
    """Takes a leading title (front matter 'title:', '# Title' or 'Title\\n===') off the text."""
    title = None
    m = _FRONT_MATTER.match(text)
    if m:
        for line in m.group(1).splitlines():
            key, _, value = line.partition(":")
            if key.strip().lower() == "title" and value.strip():
                title = value.strip().strip("\"'")
        text = text[m.end() :]
    for pattern in (_H1, _SETEXT_H1):
        m = pattern.match(text)
        if m:
            title = title or m.group(1).strip()
            if title == m.group(1).strip():
                text = text[m.end() :]
            break
    return title, text.lstrip("\n")


def title_from_filename(path: Path) -> str:
    stem = path.stem.strip()
    if " " not in stem:  # "the-lamp-room" or "the_lamp_room"
        stem = re.sub(r"[-_]+", " ", stem)
    # "01 - Arrival", "01. Arrival" or "01-arrival" -> "Arrival"
    stem = re.sub(r"^\d+\s*[-.)_]?\s+", "", stem).strip() or stem
    return stem[:1].upper() + stem[1:] if stem else "Untitled chapter"


def import_chapter(path: Path) -> Chapter:
    """Reads one Markdown or text file as a chapter. Raises ProjectError if it can't be read."""
    suffix = path.suffix.lower()
    if suffix not in IMPORT_SUFFIXES:
        raise ProjectError(f"{path.name} isn't a Markdown or text file.")
    try:
        text = read_text_file(path)
    except OSError as exc:
        raise ProjectError(f"Can't read {path.name}: {exc.strerror or exc}.") from exc
    if suffix in MARKDOWN_SUFFIXES:
        title, body = split_markdown_title(text)
        fmt = MARKDOWN
    else:
        title, body, fmt = None, text.strip("\n"), TEXT
    return Chapter(
        title=title or title_from_filename(path),
        text=body,
        format=fmt,
        base_dir=path.parent,
        source_name=path.name,
    )


# ---- Project files -----------------------------------------------------------------------------


def _rel(path: Path | None, root: Path) -> str | None:
    if path is None:
        return None
    try:
        return Path(os.path.relpath(path, root)).as_posix()
    except ValueError:  # Another drive on Windows: keep it absolute.
        return str(path)


def _abs(value: str | None, root: Path) -> Path | None:
    if not value:
        return None
    p = Path(value)
    return p if p.is_absolute() else (root / p).resolve()


def to_project_dict(book: Book, project_path: Path) -> dict:
    root = project_path.parent
    return {
        "format": PROJECT_FORMAT,
        "version": PROJECT_VERSION,
        "book": {
            "title": book.title,
            "subtitle": book.subtitle,
            "author": book.author,
            "language": book.language,
            "publisher": book.publisher,
            "description": book.description,
            "cover": _rel(book.cover, root),
            "cover_colour": book.cover_colour,
            "style": book.style,
            "font": book.font,
            "layout": book.layout,
            "identifier": book.identifier,
        },
        "chapters": [
            {
                "id": ch.id,
                "title": ch.title,
                "format": ch.format,
                "base_dir": _rel(ch.base_dir, root),
                "source_name": ch.source_name,
                "text": ch.text,
            }
            | ({"kind": ch.kind} if ch.kind else {})
            for ch in book.chapters
        ],
    }


def from_project_dict(data: object, project_path: Path) -> Book:
    root = project_path.parent
    if not isinstance(data, dict) or data.get("format") != PROJECT_FORMAT:
        raise ProjectError(f"{project_path.name} isn't a Pagatica project.")
    if not isinstance(data.get("version"), int) or data["version"] > PROJECT_VERSION:
        raise ProjectError(
            f"{project_path.name} was saved by a newer Pagatica. Update Pagatica to open it."
        )
    meta = data.get("book") or {}
    chapters_data = data.get("chapters") or []
    if not isinstance(meta, dict) or not isinstance(chapters_data, list):
        raise ProjectError(f"{project_path.name} is damaged and can't be opened.")

    def text(d: dict, key: str, default: str = "") -> str:
        value = d.get(key, default)
        return value if isinstance(value, str) else default

    book = Book(
        title=text(meta, "title"),
        subtitle=text(meta, "subtitle"),
        author=text(meta, "author"),
        language=text(meta, "language", "en") or "en",
        publisher=text(meta, "publisher"),
        description=text(meta, "description"),
        cover=_abs(text(meta, "cover") or None, root),
        cover_colour=text(meta, "cover_colour"),
        style=text(meta, "style", "classic") or "classic",
        font=text(meta, "font"),
        layout=clean_layout(meta.get("layout")),
        identifier=text(meta, "identifier") or new_identifier(),
    )
    for item in chapters_data:
        if not isinstance(item, dict):
            continue
        fmt = text(item, "format", MARKDOWN)
        book.chapters.append(
            Chapter(
                id=text(item, "id") or uuid.uuid4().hex,
                title=text(item, "title", "Untitled chapter"),
                text=text(item, "text"),
                format=fmt if fmt in FORMATS else MARKDOWN,
                base_dir=_abs(text(item, "base_dir") or None, root),
                source_name=text(item, "source_name"),
                kind=text(item, "kind"),
            )
        )
    return book


def save_project(book: Book, path: Path) -> None:
    """Writes the project to a temporary file first, so a failed save never damages the old one."""
    data = json.dumps(to_project_dict(book, path), ensure_ascii=False, indent=2)
    tmp = path.with_name(f".{path.name}.saving")
    try:
        tmp.write_text(data + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise ProjectError(f"Can't save {path.name}: {exc.strerror or exc}.") from exc


def load_project(path: Path) -> Book:
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ProjectError(f"Can't open {path.name}: {exc.strerror or exc}.") from exc
    except UnicodeDecodeError as exc:
        raise ProjectError(f"{path.name} isn't a Pagatica project.") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"{path.name} is damaged and can't be opened.") from exc
    return from_project_dict(data, path)
