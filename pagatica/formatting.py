"""Markdown formatting for the editor's buttons.

Each function takes the chapter text and the selection (start, end) and returns the new text
with the selection to show afterwards. No Qt here, so it is easy to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import count

BOLD, ITALIC = "bold", "italic"
SCENE_BREAK = "* * *"

_HEADING = re.compile(r"^(#{1,6})\s+")
_QUOTE = re.compile(r"^>\s?")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+")
# Block markup at the start of a line, kept outside bold and italic marks.
_PREFIX = re.compile(r"^\s*(?:#{1,6}\s+|>\s?|(?:[-+]|\d+[.)])\s+|\*\s+(?!\*))*")


@dataclass
class Edit:
    text: str
    start: int
    end: int


def _is_word(ch: str) -> bool:
    return ch.isalnum() or ch in "_'’-"


def _line_span(text: str, start: int, end: int) -> tuple[int, int]:
    """Start and end of the whole lines the selection touches."""
    if end > start and text[end - 1] == "\n":
        end -= 1  # A selection that ends at the start of a line leaves that line alone
    a = text.rfind("\n", 0, start) + 1
    b = text.find("\n", end)
    return a, len(text) if b < 0 else b


def _replace_lines(text: str, start: int, end: int, fn) -> Edit:
    a, b = _line_span(text, start, end)
    old = text[a:b].split("\n")
    new = fn(old)
    block = "\n".join(new)
    result = text[:a] + block + text[b:]
    if start == end and len(old) == 1:
        # Just a cursor: keep it where it was in the line's text.
        delta = len(new[0]) - len(old[0])
        pos = min(max(a, start + delta), a + len(new[0]))
        return Edit(result, pos, pos)
    return Edit(result, a, a + len(block))


# ---- Bold and italic ----------------------------------------------------------------------------


def toggle_emphasis(text: str, start: int, end: int, kind: str) -> Edit:
    """Turns bold or italic on or off for the selection, or the word at the cursor."""
    if "\n" not in text[start:end]:
        return _toggle_span(text, start, end, kind)

    def each(lines):
        out = []
        for line in lines:
            body_end = len(line.rstrip())
            body_start = _PREFIX.match(line).end()
            if body_start < body_end:
                line = _toggle_span(line, body_start, body_end, kind).text
            out.append(line)
        return out

    return _replace_lines(text, start, end, each)


def _toggle_span(text: str, start: int, end: int, kind: str) -> Edit:
    if start == end:
        a, b = start, end
        while a > 0 and _is_word(text[a - 1]):
            a -= 1
        while b < len(text) and _is_word(text[b]):
            b += 1
        if a == b:
            # Nothing to wrap: put the marks in and the cursor between them.
            mark = "**" if kind == BOLD else "*"
            return Edit(
                text[:start] + mark * 2 + text[start:], start + len(mark), start + len(mark)
            )
        start, end = a, b
    # Markdown wants the marks right against the words, not around spaces.
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        return Edit(text, start, end)
    # Count marks already there, just outside the selection or just inside it.
    k = 0
    while (
        k < 3
        and start - k - 1 >= 0
        and end + k < len(text)
        and text[start - k - 1] == "*"
        and text[end + k] == "*"
    ):
        k += 1
    start, end = start - k, end + k
    span = text[start:end]
    n = 0
    while n < 3 and 2 * (n + 1) < len(span) and span[n] == "*" and span[-1 - n] == "*":
        n += 1
    core = span[n : len(span) - n]
    bold, italic = n >= 2, n % 2 == 1
    if kind == BOLD:
        bold = not bold
    else:
        italic = not italic
    mark = "*" * (2 * bold + italic)
    result = text[:start] + mark + core + mark + text[end:]
    return Edit(result, start + len(mark), start + len(mark) + len(core))


# ---- Headings, quotes and lists -----------------------------------------------------------------


def heading_level(line: str) -> int:
    """0 for body text, else 1 to 6."""
    m = _HEADING.match(line)
    return len(m.group(1)) if m else 0


def set_heading(text: str, start: int, end: int, level: int) -> Edit:
    """Makes the selected lines a heading of this level. The same level again makes them body
    text, and level 0 always does."""

    def each(lines):
        filled = [line for line in lines if line.strip()]
        if level and filled and all(heading_level(line) == level for line in filled):
            target = 0
        else:
            target = level
        out = []
        for line in lines:
            bare = _HEADING.sub("", line, count=1)
            out.append(f"{'#' * target} {bare}" if target and bare.strip() else bare)
        return out

    return _replace_lines(text, start, end, each)


def toggle_quote(text: str, start: int, end: int) -> Edit:
    def each(lines):
        filled = [line for line in lines if line.strip()]
        if filled and all(_QUOTE.match(line) for line in filled):
            return [_QUOTE.sub("", line, count=1) for line in lines]
        # Blank lines get a bare ">" so the passage stays one quote.
        return [
            line if _QUOTE.match(line) else (f"> {line}" if line.strip() else ">") for line in lines
        ]

    return _replace_lines(text, start, end, each)


def toggle_list(text: str, start: int, end: int, numbered: bool) -> Edit:
    """Makes the selected lines a bulleted or numbered list, or plain lines if they already are."""

    def is_kind(line):
        m = _LIST.match(line)
        return bool(m) and m.group(2)[0].isdigit() == numbered and line.strip() != SCENE_BREAK

    a, b = _line_span(text, start, end)
    lines = text[a:b].split("\n")
    filled = [line for line in lines if line.strip()]
    if filled and all(is_kind(line) for line in filled):
        return _replace_lines(
            text, start, end, lambda ls: [_LIST.sub(r"\1", x, count=1) for x in ls]
        )

    out, number = [], 1
    for line in lines:
        if not line.strip():
            out.append(line)
            continue
        m = _LIST.match(line)
        indent, bare = (m.group(1), line[m.end() :]) if m else ("", line)
        out.append(f"{indent}{number}. {bare}" if numbered else f"{indent}- {bare}")
        number += 1
    block = "\n".join(out)

    # Markdown only sees a list when a blank line parts it from the paragraphs around it.
    def needs_gap(line: str) -> bool:
        return bool(line.strip()) and not _LIST.match(line)

    prev = text[:a].rstrip("\n").rsplit("\n", 1)[-1] if a > 0 and text[a - 2 : a] != "\n\n" else ""
    nxt = text[b + 1 :].split("\n", 1)[0] if b < len(text) else ""
    lead = "\n" if needs_gap(prev) else ""
    tail = "\n" if needs_gap(nxt) else ""
    result = text[:a] + lead + block + tail + text[b:]
    if start == end and len(lines) == 1:
        pos = a + len(lead) + len(block)
        return Edit(result, pos, pos)
    return Edit(result, a + len(lead), a + len(lead) + len(block))


# ---- Scene breaks, links and footnotes ----------------------------------------------------------


def insert_scene_break(text: str, start: int, end: int) -> Edit:
    """Puts * * * on a line of its own after the current paragraph, with the cursor after it."""
    _, b = _line_span(text, start, end)
    before, after = text[:b].rstrip("\n"), text[b:].lstrip("\n")
    lead = "\n\n" if before.strip() else ""
    result = before + lead + SCENE_BREAK + "\n\n" + after
    pos = len(before) + len(lead) + len(SCENE_BREAK) + 2
    return Edit(result, pos, pos)


def insert_link(text: str, start: int, end: int, url: str) -> Edit:
    """Makes the selection a link to url. With nothing selected the address is the link text."""
    url = url.strip()
    if not url:
        return Edit(text, start, end)
    label = text[start:end].strip() or url
    link = f"[{label}]({url.replace(' ', '%20')})"
    result = text[:start] + link + text[end:]
    return Edit(result, start + len(link), start + len(link))


def insert_footnote(text: str, start: int, end: int, note: str) -> Edit:
    """Puts a footnote's number after the selection, or after the word at the cursor, and the
    note itself at the end of the chapter. The book numbers the notes in reading order, so the
    number here only has to be free."""
    paragraphs = [line.strip() for line in note.splitlines() if line.strip()]
    if not paragraphs:
        return Edit(text, start, end)
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        while 0 < end < len(text) and _is_word(text[end - 1]) and _is_word(text[end]):
            end += 1
    line_start = text.rfind("\n", 0, end) + 1
    end = max(end, line_start + _PREFIX.match(text[line_start:].split("\n", 1)[0]).end())
    used = set(re.findall(r"\[\^([^\]]*)\]", text))
    number = next(n for n in count(1) if str(n) not in used)
    mark = f"[^{number}]"
    body = (text[:end] + mark + text[end:]).rstrip()
    # Later paragraphs of a note are indented, or Markdown takes them for the chapter's own.
    result = f"{body}\n\n{mark}: " + "\n\n    ".join(paragraphs) + "\n"
    pos = end + len(mark)
    return Edit(result, pos, pos)
