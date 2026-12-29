"""Markdown formatting for the editor's buttons.

Each function takes the chapter text and the selection (start, end) and returns the new text
with the selection to show afterwards. No Qt here, so it is easy to test.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import count

BOLD, ITALIC, UNDERLINE = "bold", "italic", "underline"
SCENE_BREAK = "* * *"

# Markdown has no mark for underline, so it is written as a tag.
UNDERLINED = re.compile(r"<u>(.*?)</u>")

_HEADING = re.compile(r"^(#{1,6})\s+")
_QUOTE = re.compile(r"^>\s?")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+")
# Block markup at the start of a line, kept outside bold, italic and underline marks.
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


# ---- Bold, italic and underline -----------------------------------------------------------------


def toggle_emphasis(text: str, start: int, end: int, kind: str) -> Edit:
    """Turns bold, italic or underline on or off for the selection, or the word at the cursor."""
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


def _remove_underline(text: str, start: int, end: int) -> Edit | None:
    """Removes the underline the selection or cursor is in, if there is one."""
    a, b = _line_span(text, start, end)
    for m in UNDERLINED.finditer(text, a, b):
        if m.start() <= start and end <= m.end():
            shift, last = m.start(1) - m.start(), m.end(1)
            start, end = (min(max(i, m.start(1)), last) - shift for i in (start, end))
            return Edit(text[: m.start()] + m[1] + text[m.end() :], start, end)
    return None


def _toggle_span(text: str, start: int, end: int, kind: str) -> Edit:
    if kind == UNDERLINE and (edit := _remove_underline(text, start, end)):
        return edit
    if start == end:
        a, b = start, end
        while a > 0 and _is_word(text[a - 1]):
            a -= 1
        while b < len(text) and _is_word(text[b]):
            b += 1
        if a == b:
            # Nothing to wrap: put the marks in and the cursor between them.
            mark, close = {BOLD: ("**", "**"), ITALIC: ("*", "*"), UNDERLINE: ("<u>", "</u>")}[kind]
            at = start + len(mark)
            return Edit(text[:start] + mark + close + text[start:], at, at)
        start, end = a, b
    # Markdown wants the marks right against the words, not around spaces.
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        return Edit(text, start, end)
    if kind == UNDERLINE:
        core = UNDERLINED.sub(r"\1", text[start:end])  # One underline, not one inside another
        at = start + len("<u>")
        return Edit(f"{text[:start]}<u>{core}</u>{text[end:]}", at, at + len(core))
    if text[:start].endswith("*<u>") and text.startswith("</u>*", end):
        start, end = start - len("<u>"), end + len("</u>")  # The marks are outside the underline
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


# ---- Scene breaks and links ---------------------------------------------------------------------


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


# ---- Footnotes ----------------------------------------------------------------------------------

_MARK = re.compile(r"\[\^([^\]\n]+)\]")
_DEFINITION = re.compile(r"^ {0,3}\[\^([^\]\n]+)\]:[ \t]*")
# Lines that Markdown reads by their start, so a line break before them matters.
_STRUCTURE = re.compile(r"\s|>|\||(?:[-*+]|#{1,6}|\d+[.)])\s")


@dataclass
class Footnote:
    label: str
    note: str  # As the user edits it: one line for each paragraph
    uses: int  # How many marks in the text lead to it


def _definitions(text: str) -> list[tuple[str, int, int, str]]:
    """Each note in the chapter: its label, where it starts and ends, and its Markdown."""
    found = []
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    i = 0
    while i < len(lines):
        m = _DEFINITION.match(lines[i])
        if not m:
            i += 1
            continue
        body, last, j = [lines[i][m.end() :].rstrip("\n")], i, i + 1
        gap = False
        while j < len(lines):
            line = lines[j].rstrip("\n")
            if not line.strip():
                gap = True
                body.append("")
            elif _DEFINITION.match(line) or (gap and not line.startswith(("    ", "\t"))):
                break
            else:
                gap = False
                body.append(re.sub(r"^(?:\t| {1,4})", "", line))
                last = j
            j += 1
        end = starts[last] + len(lines[last].rstrip("\n"))
        found.append((m[1], starts[i], end, "\n".join(body).strip("\n")))
        i = last + 1
    return found


def _marks(text: str, label: str | None = None) -> list[re.Match]:
    """The footnote marks in the text, without the ones that start a note."""
    starts = {text.index("[", start) for _label, start, _end, _note in _definitions(text)}
    return [
        m
        for m in _MARK.finditer(text)
        if m.start() not in starts and (label is None or m[1] == label)
    ]


def _joins(line: str, following: str) -> bool:
    """True if Markdown shows the two lines as one paragraph."""
    return bool(
        line.strip()
        and following.strip()
        and not line.endswith(("  ", "\\"))
        and not line.startswith(("|", ">"))
        and not _STRUCTURE.match(following)
    )


def _note_to_edit(markdown: str) -> str:
    """Joins wrapped lines, because a line break in the footnote window is a new paragraph."""
    if "```" in markdown or "~~~" in markdown:
        return markdown
    out: list[str] = []
    for line in markdown.split("\n"):
        if out and _joins(out[-1], line):
            out[-1] += f" {line}"
        else:
            out.append(line)
    return "\n".join(out)


def _note_to_markdown(note: str) -> str:
    """The note as it goes after its mark. Later paragraphs are indented, or Markdown takes them
    for the chapter's own."""
    code = "```" in note or "~~~" in note
    out: list[str] = []
    for line in note.strip().splitlines():
        if not line.strip():
            if out[-1] or code:
                out.append("")
            continue
        if not code and _joins(out[-1] if out else "", line):
            out.append("")
        out.append(f"    {line}" if out else line)
    return "\n".join(out)


def footnote_at(text: str, start: int, end: int) -> Footnote | None:
    """The footnote whose mark or note the cursor is on."""
    if "[^" not in text:
        return None
    label = next((m[1] for m in _marks(text) if m.start() <= start and end <= m.end()), None)
    notes = _definitions(text)
    if label is None:
        label = next((x for x, a, b, _note in notes if a <= start and end <= b), None)
    if label is None:
        return None
    # Of two notes with the same mark, the book shows the last.
    note = next((n for x, _a, _b, n in reversed(notes) if x == label), "")
    return Footnote(label, _note_to_edit(note), len(_marks(text, label)))


def update_footnote(text: str, start: int, end: int, label: str, note: str) -> Edit:
    """Changes a note's text. A mark that had no note gets one."""
    new = f"[^{label}]: {_note_to_markdown(note)}"
    spans = [(a, b) for x, a, b, _note in _definitions(text) if x == label]
    if not spans:
        return Edit(f"{text.rstrip()}\n\n{new}\n", start, end)
    a, b = spans[-1]
    result = text[:a] + new + text[b:]
    if start > a:  # The cursor is in the note, or after it
        start = end = a + len(new) if start <= b else start + len(new) - (b - a)
    return Edit(result, start, end)


def remove_footnote(text: str, start: int, end: int, label: str) -> Edit:
    """Takes out a note and every mark that leads to it."""
    spans = [m.span() for m in _marks(text, label)]
    for x, a, b, _note in _definitions(text):
        if x == label:
            while b < len(text) and text[b] == "\n":
                b += 1
            if b < len(text) and a and text[a - 2 : a] != "\n\n":
                b -= 1  # Keeps a blank line, or what follows would join the note above
            spans.append((a, b))
    result, pos = text, start
    for a, b in sorted(spans, reverse=True):
        result = result[:a] + result[b:]
        if pos > a:
            pos = a if pos <= b else pos - (b - a)
    if any(b == len(text) for _a, b in spans):
        result = result.rstrip("\n") + ("\n" if text.endswith("\n") else "")
    pos = min(pos, len(result))
    return Edit(result, pos, pos)


def insert_footnote(text: str, start: int, end: int, note: str) -> Edit:
    """Puts a footnote's number after the selection, or after the word at the cursor, and the
    note itself at the end of the chapter. The book numbers the notes in reading order, so the
    number here only has to be free."""
    if not note.strip():
        return Edit(text, start, end)
    while end > start and text[end - 1].isspace():
        end -= 1
    if start == end:
        while 0 < end < len(text) and _is_word(text[end - 1]) and _is_word(text[end]):
            end += 1
    line_start = text.rfind("\n", 0, end) + 1
    end = max(end, line_start + _PREFIX.match(text[line_start:].split("\n", 1)[0]).end())
    used = {m[1] for m in _MARK.finditer(text)}
    number = next(n for n in count(1) if str(n) not in used)
    mark = f"[^{number}]"
    body = (text[:end] + mark + text[end:]).rstrip()
    result = f"{body}\n\n{mark}: {_note_to_markdown(note)}\n"
    pos = end + len(mark)
    return Edit(result, pos, pos)
