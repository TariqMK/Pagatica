"""Front and back matter: the pages before and after the chapters, with a starting text.
Also the sections that chapters are grouped in."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .book import SECTION, Book, Chapter, chapter_labels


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


def _filled(kind: str, book: Book, year: str) -> str:
    """A page's starting text, with the book's details in it."""
    page = PAGES[kind]
    values = {
        "title": book.title.strip(),
        "subtitle": book.subtitle.strip(),
        "author": author_names(book),
        "publisher": book.publisher.strip(),
        "year": year,
    }
    blocks = []
    for block in page.text.split("\n\n"):
        needs = [k for k in ("title", "subtitle", "publisher") if f"{{{k}}}" in block]
        if all(values[k] for k in needs):
            blocks.append(block.format(**values).strip())
    return "\n\n".join(b for b in blocks if b)


def new_page(kind: str, book: Book) -> Chapter:
    text = _filled(kind, book, str(date.today().year))
    return Chapter(title=PAGES[kind].name, text=text, kind=kind)


def follow_details(book: Book, before: Book | None = None) -> list[Chapter]:
    """Updates the pages that show the book's details, and returns those that changed.

    before: the book with its details as they were. A page that still has exactly the text made
    from them follows the new ones. Any other text is the writer's own and stays. A blank title
    page, from a page added before the details were known, is always filled in."""
    changed = []
    for ch in book.chapters:
        page = page_of(ch)
        if not page or "{" not in page.text:
            continue
        found = re.search(r"© (\d{4})", ch.text)
        year = found[1] if found else str(date.today().year)  # Keeps the year the page was made
        blank = ch.kind == "title" and not ch.text.strip()
        if blank or (before and ch.text == _filled(ch.kind, before, year)):
            text = _filled(ch.kind, book, year)
            if text != ch.text:
                ch.text = text
                changed.append(ch)
    return changed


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


# ---- Sections ----------------------------------------------------------------------------------
# A section is an entry in the chapter list. It holds every entry after it, up to the next section
# or the first page of back matter.


def is_section(ch: Chapter) -> bool:
    return ch.kind == SECTION


def _can_be_inside(ch: Chapter) -> bool:
    page = page_of(ch)
    return not is_section(ch) and (page is None or page.front)


def section_end(chapters: list[Chapter], at: int) -> int:
    """The index after the last entry of the section at this index."""
    end = at + 1
    while end < len(chapters) and _can_be_inside(chapters[end]):
        end += 1
    return end


def inside_section(chapters: list[Chapter]) -> list[bool]:
    """Whether each entry is inside a section."""
    flags, open_ = [], False
    for ch in chapters:
        inside = open_ and _can_be_inside(ch)
        flags.append(inside)
        open_ = inside or is_section(ch)
    return flags


def grouped[T](items: list[T], inside: list[bool]) -> list[tuple[T, list[T]]]:
    """Each outer item with the items inside it, for a contents list with two levels."""
    groups: list[tuple[T, list[T]]] = []
    for item, within in zip(items, inside, strict=True):
        if within and groups:
            groups[-1][1].append(item)
        else:
            groups.append((item, []))
    return groups


def section_place(chapters: list[Chapter], after: int) -> int:
    """Where a new section goes: after this chapter, or after the whole section at this index."""
    if 0 <= after < len(chapters) and is_section(chapters[after]):
        return section_end(chapters, after)
    return chapter_place(chapters, after)


def _moved(chapters: list[Chapter], start: int, end: int, before: int) -> list[Chapter]:
    """The list with entries start to end moved in front of the one at index before."""
    block = chapters[start:end]
    if before <= start:
        return chapters[:before] + block + chapters[before:start] + chapters[end:]
    return chapters[:start] + chapters[end:before] + block + chapters[before:]


def stepped(chapters: list[Chapter], at: int, step: int) -> list[Chapter] | None:
    """The list with one entry moved a place up (-1) or down (1), or None if it can't move.

    A section trades places with the section beside it, and takes its chapters along. With only
    chapters above it, it starts one chapter earlier instead."""
    if not 0 <= at < len(chapters) or not 0 <= at + step < len(chapters):
        return None
    if not is_section(chapters[at]):
        return _moved(chapters, at, at + 1, at - 1 if step < 0 else at + 2)
    end = section_end(chapters, at)
    if step > 0:
        if end == len(chapters) or not is_section(chapters[end]):
            return None
        return _moved(chapters, at, end, section_end(chapters, end))
    above = next((i for i in range(at - 1, -1, -1) if not _can_be_inside(chapters[i])), None)
    if above is not None and is_section(chapters[above]):
        return _moved(chapters, at, end, above)
    return None if chapters[at - 1].kind else _moved(chapters, at, at + 1, at - 1)


def dropped_section(chapters: list[Chapter], at: int, before: int) -> list[Chapter]:
    """The list after the section at this index is dropped in front of the entry at index before.

    Among its own chapters, or those just above it, only the place where the section starts
    changes. Anywhere else the section moves with its chapters, and never splits another one."""
    end = section_end(chapters, at)
    group = first = at
    while group and _can_be_inside(chapters[group - 1]):
        group -= 1
    while first and not chapters[first - 1].kind:
        first -= 1
    if group <= before <= end:
        return _moved(chapters, at, at + 1, max(before, first))
    while before < len(chapters) and _can_be_inside(chapters[before]):
        before += 1
    return _moved(chapters, at, end, before)
