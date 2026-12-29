"""Front and back matter: the pages before and after the chapters, with a starting text."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .book import Book, Chapter, chapter_labels


@dataclass(frozen=True)
class Page:
    kind: str
    name: str
    front: bool
    epub_type: str
    text: str  # {title}, {subtitle}, {author}, {publisher} and {year} come from the book's details
    heading: bool = True  # Shows its name at the top of the page
    centred: bool = False
    automatic: bool = False  # Made from the book each time, so it has no text of its own


# In the order they appear in a book.
PAGES = {
    p.kind: p
    for p in (
        Page("title", "Title Page", True, "titlepage",
             "# {title}\n\n{subtitle}\n\n{author}\n\n{publisher}",
             heading=False, centred=True),
        Page("copyright", "Copyright", True, "copyright-page",
             "Copyright © {year} {author}\n\nAll rights reserved. No part of this book may be "
             "copied or shared without permission from the author.\n\nPublished by {publisher}",
             heading=False),
        Page("dedication", "Dedication", True, "dedication", "*For …*",
             heading=False, centred=True),
        Page("epigraph", "Epigraph", True, "epigraph", "*“A line that opens the book.”*\n\n"
             "Who said it", heading=False, centred=True),
        Page("contents", "Contents", True, "toc", "", automatic=True),
        Page("foreword", "Foreword", True, "foreword", ""),
        Page("introduction", "Introduction", True, "introduction", ""),
        Page("afterword", "Afterword", False, "afterword", ""),
        Page("acknowledgements", "Acknowledgements", False, "acknowledgments", "Thank you to …"),
        Page("about", "About the Author", False, "backmatter", "{author} …"),
        Page("also", "Also by the Author", False, "backmatter", "- *Another book*"),
    )
}  # fmt: skip
_ORDER = {kind: n for n, kind in enumerate(PAGES)}


def page_of(ch: Chapter) -> Page | None:
    return PAGES.get(ch.kind)


def is_automatic(ch: Chapter) -> bool:
    page = page_of(ch)
    return bool(page and page.automatic)


def contents_entries(book: Book) -> list[tuple[int, str]]:
    """What the Contents page lists: each chapter's index and name. Pages that show no heading,
    such as the title page and the copyright, are left out, as in a printed book."""
    return [
        (i, label)
        for i, (ch, label) in enumerate(zip(book.chapters, chapter_labels(book), strict=True))
        if not (page := page_of(ch)) or (page.heading and not page.automatic)
    ]


def author_names(book: Book) -> str:
    """The authors as a reader sees them: "Ada Moss and Ben Lee"."""
    names = [a.strip() for a in book.author.split(";") if a.strip()]
    return " and ".join(names) if len(names) < 3 else ", ".join(names)


def new_page(kind: str, book: Book) -> Chapter:
    page = PAGES[kind]
    values = {
        "title": book.title.strip(),
        "subtitle": book.subtitle.strip(),
        "author": author_names(book),
        "publisher": book.publisher.strip(),
        "year": str(date.today().year),
    }
    blocks = []
    for block in page.text.split("\n\n"):
        needs = [k for k in ("title", "subtitle", "publisher") if f"{{{k}}}" in block]
        if all(values[k] for k in needs):
            blocks.append(block.format(**values).strip())
    text = "\n\n".join(b for b in blocks if b)
    return Chapter(title=page.name, text=text, kind=kind)


def place_for(chapters: list[Chapter], kind: str) -> int:
    """Where a new page goes: with its own kind of matter, in the usual book order."""
    if PAGES[kind].front:
        at = 0
        for i, ch in enumerate(chapters):
            p = page_of(ch)
            if p and p.front and _ORDER[ch.kind] < _ORDER[kind]:
                at = i + 1
        return at
    at = len(chapters)
    for i in range(len(chapters) - 1, -1, -1):
        p = page_of(chapters[i])
        if not p or p.front:
            break
        if _ORDER[chapters[i].kind] > _ORDER[kind]:
            at = i
    return at


def chapter_place(chapters: list[Chapter], after: int) -> int:
    """Where a new chapter goes after the page at this index: never among the front or back
    matter."""
    at = after + 1 if after >= 0 else len(chapters)
    front = max((i + 1 for i, c in enumerate(chapters) if (p := page_of(c)) and p.front), default=0)
    back = next(
        (i for i, c in enumerate(chapters) if (p := page_of(c)) and not p.front), len(chapters)
    )
    return min(max(at, front), max(back, front))
