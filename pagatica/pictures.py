"""Pictures in a chapter: reads, writes and moves the Markdown line that places a picture.

A placed picture is one line of its own:
    ![Description](pictures/lens.svg "Caption"){.picture .left width=40%}
No Qt here, so it is easy to test.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from .formatting import ALIGN_LINE, Edit

LEFT, CENTER, RIGHT, FULL = "left", "center", "right", "full"
POSITIONS = (LEFT, CENTER, RIGHT, FULL)
MIN_WIDTH, MAX_WIDTH, DEFAULT_WIDTH = 10, 100, 60

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
}

_LINE = re.compile(
    r'^ {0,3}!\[(?P<alt>(?:\\.|[^\]\\])*)\]\((?P<src><[^>]*>|[^\s"]*?)'
    r'(?:\s+"(?P<title>.*)")?\s*\)(?P<attrs>\{:?[^}]*\})?\s*$'
)
_WIDTH = re.compile(r'width="?(\d+)%')
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


@dataclass(frozen=True)
class Picture:
    src: str  # As written in the text: percent-encoded, relative to the chapter's folder
    alt: str = ""
    caption: str = ""
    position: str = ""  # Empty for a plain Markdown picture that was never placed
    width: int = DEFAULT_WIDTH  # Percent of the text width


def parse(line: str) -> Picture | None:
    """The picture on this line, or None if the line isn't a picture by itself."""
    m = _LINE.match(line)
    if not m:
        return None
    attrs = m["attrs"] or ""
    names = re.findall(r"\.([\w-]+)", attrs)
    position = ""
    if "picture" in names:
        position = next((p for p in POSITIONS if p in names), CENTER)
    w = _WIDTH.search(attrs)
    width = min(MAX_WIDTH, max(MIN_WIDTH, int(w[1]))) if w else DEFAULT_WIDTH
    return Picture(
        src=m["src"].strip("<>"),
        alt=re.sub(r"\\([\\\[\]])", r"\1", m["alt"]),
        caption=(m["title"] or "").replace("&quot;", '"').replace("&amp;", "&"),
        position=position,
        width=width,
    )


def markup(pic: Picture) -> str:
    alt = re.sub(r"([\\\[\]])", r"\\\1", pic.alt.replace("\n", " "))
    caption = pic.caption.replace("\n", " ").replace("&", "&amp;").replace('"', "&quot;")
    title = f' "{caption}"' if caption else ""
    line = f"![{alt}]({pic.src}{title})"
    position = pic.position or (CENTER if caption else "")
    if position == FULL:
        line += "{.picture .full}"
    elif position:
        line += f"{{.picture .{position} width={pic.width}%}}"
    return line


# ---- Files --------------------------------------------------------------------------------------


def source_for(path: Path, base_dir: Path | None) -> str:
    """How the text names this file: relative to the chapter's folder, or a full file address."""
    path = path.absolute()
    if base_dir is not None:
        try:
            rel = Path(os.path.relpath(path, base_dir)).as_posix()
            return re.sub(
                r'[\s()<>"%#?&:\[\]\\]',
                lambda m: "".join(f"%{b:02X}" for b in m[0].encode()),
                rel,
            )
        except ValueError:  # Another drive on Windows
            pass
    return path.as_uri()


def path_for(src: str, base_dir: Path | None) -> Path | None:
    """The file a picture address names. None if it isn't a file address or has no folder yet."""
    parts = urlsplit(src)
    if parts.scheme == "file":
        return Path(url2pathname(parts.path))
    if parts.scheme or not parts.path:
        return None
    path = Path(unquote(parts.path))
    if path.is_absolute():
        return path
    return base_dir / path if base_dir is not None else None


_ANY = re.compile(
    r'!\[(?:\\.|[^\]\\])*\]\(\s*(?P<md><[^>]*>|[^\s")]+)|<img\b[^>]*?\bsrc\s*=\s*"(?P<html>[^"]*)"'
)


def missing(text: str, base_dir: Path | None) -> list[tuple[int, str]]:
    """Pictures the text names whose file isn't there, as (position in the text, file name)."""
    code = [(a, b) for a, b, _n, _p in _blocks(text) if _FENCE.match(text[a:b])]
    found = []
    for m in _ANY.finditer(text):
        if any(a <= m.start() < b for a, b in code):
            continue
        src = (m["md"] or m["html"] or "").strip("<>")
        parts = urlsplit(src)
        if parts.scheme not in ("", "file") or not src:
            continue  # Web and embedded pictures get their own message
        path = path_for(src, base_dir)
        if path is None or not path.is_file():
            found.append((m.start(), Path(unquote(parts.path)).name))
    return found


def relink(text: str, base_dir: Path) -> str:
    """Turns full file addresses into relative ones, once the book has a folder."""
    lines = text.split("\n")
    for i, pic in picture_lines(text):
        if pic.src.startswith("file:"):
            path = path_for(pic.src, None)
            if path is not None:
                lines[i] = markup(replace(pic, src=source_for(path, base_dir)))
    return "\n".join(lines)


# ---- Finding and moving -------------------------------------------------------------------------


def _blocks(text: str) -> list[tuple[int, int, int, Picture | None]]:
    """Paragraphs as (start, end, first line, picture). A picture line is always its own block,
    and a fenced code block is one block, blank lines included."""
    blocks: list[tuple[int, int, int, Picture | None]] = []
    pos, start, first, end, fence = 0, None, 0, 0, ""

    def flush():
        nonlocal start
        if start is not None:
            blocks.append((start, end, first, None))
            start = None

    for n, line in enumerate(text.split("\n")):
        m = _FENCE.match(line)
        pic = None if fence or m else parse(line)
        if pic:
            flush()
            blocks.append((pos, pos + len(line), n, pic))
        elif line.strip() or fence:
            if start is None:
                start, first = pos, n
            end = pos + len(line)
            if m and not fence:
                fence = m[1]
            elif m and m[1].startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
        else:
            flush()
        pos += len(line) + 1
    flush()
    return blocks


def picture_lines(text: str) -> list[tuple[int, Picture]]:
    """Every picture that has a line of its own, with its line number."""
    return [(first, pic) for _a, _b, first, pic in _blocks(text) if pic]


# A paragraph's line number, carried through to the preview in private-use characters. "+" means
# the paragraph is one block on the page, so a picture can also be dropped just before it.
MARK = re.compile("\ue000(\\d+)(\\+?)\ue001")
# Blocks that can't take a mark: code, tables, notes, link addresses, HTML (but underlined
# text can), rules, the lines under headings.
_UNMARKED = re.compile(r"^(?: {4}|\t| {0,3}(?:`{3}|~{3}|<(?!u>)|\[[^\]]+\]:))|\|")
_RULE = re.compile(r"^[\s*_=#~-]+$")
_MANY = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|>|:)")


def _marked(text: str, lines: list[str]) -> None:
    for a, b, first, pic in _blocks(text):
        block = text[a:b]
        last = first + block.count("\n")
        if m := ALIGN_LINE.match(block):
            block = block[m.end() + 1 :]
        if pic or _UNMARKED.search(block) or _RULE.match(lines[last]):
            continue
        if lines[last].rstrip().endswith(("#", "}", "\\")):
            continue
        plus = "" if _MANY.match(block) else "+"
        # At the end, after a space, so curly quotes and emphasis come out as they would without.
        lines[last] = f"{lines[last].rstrip()} \ue000{first}{plus}\ue001"


def spaced(text: str, numbered: bool = False) -> str:
    """Puts blank lines round picture lines, so each becomes its own paragraph.

    numbered: adds line numbers, so a click or a drop in the preview finds its place in the text:
    data-line on pictures and a MARK at the end of other paragraphs."""
    lines = text.split("\n")
    if numbered:
        _marked(text, lines)
    for i, _pic in picture_lines(text):
        line = lines[i].strip()
        if numbered:
            line = (
                f"{line[:-1]} data-line={i}}}" if line.endswith("}") else f"{line}{{data-line={i}}}"
            )
        lines[i] = f"\n{line}\n"
    return "\n".join(lines)


def _block_at(text: str, pos: int) -> int | None:
    for i, (a, b, _n, _p) in enumerate(_blocks(text)):
        if a <= pos <= b:
            return i
    return None


def picture_at(text: str, pos: int) -> Picture | None:
    i = _block_at(text, pos)
    return None if i is None else _blocks(text)[i][3]


def insert(text: str, pos: int, pics: list[Picture]) -> Edit:
    """Places pictures after the paragraph at pos, or before it if pos is at its very start.
    The cursor ends on the last picture's line."""
    i = _block_at(text, pos)
    if i is not None:
        a, b, _n, _p = _blocks(text)[i]
        pos = a if pos == a else b
    before, after = text[:pos].rstrip("\n"), text[pos:].lstrip("\n")
    if not before.strip():
        before = ""
    lead = "\n\n" if before else ""
    block = "\n\n".join(markup(p) for p in pics)
    result = before + lead + block + "\n\n" + after
    at = len(before) + len(lead) + len(block)
    return Edit(result, at, at)


def update(text: str, pos: int, pic: Picture) -> Edit:
    """Rewrites the picture line at pos."""
    i = _block_at(text, pos)
    if i is None or _blocks(text)[i][3] is None:
        return Edit(text, pos, pos)
    a, b, _n, _p = _blocks(text)[i]
    line = markup(pic)
    return Edit(text[:a] + line + text[b:], a + len(line), a + len(line))


def can_move(text: str, pos: int, step: int) -> bool:
    i = _block_at(text, pos)
    return i is not None and 0 <= i + step < len(_blocks(text))


def move(text: str, pos: int, step: int) -> Edit:
    """Swaps the picture at pos with the paragraph before (-1) or after (1) it."""
    if not can_move(text, pos, step):
        return Edit(text, pos, pos)
    blocks = _blocks(text)
    i = _block_at(text, pos)
    a0, a1 = blocks[min(i, i + step)][:2]
    b0, b1 = blocks[max(i, i + step)][:2]
    first, gap, second = text[a0:a1], text[a1:b0], text[b0:b1]
    result = text[:a0] + second + gap + first + text[b1:]
    at = a0 + len(second) if step < 0 else b1
    return Edit(result, at, at)


def place(text: str, line: int, target: int | None, after: bool, position: str) -> Edit:
    """Moves the picture on this line next to the paragraph that starts on line target, and sets
    its side. No target: it stays where it is."""
    blocks = _blocks(text)
    here = next((i for i, b in enumerate(blocks) if b[2] == line and b[3]), None)
    if here is None:
        return Edit(text, 0, 0)
    there = next((i for i, b in enumerate(blocks) if b[2] == target), None)
    edit = update(text, blocks[here][0], replace(blocks[here][3], position=position))
    if there is None:
        return edit
    slot = there + 1 if after else there  # Counted with the picture still in its old place
    steps = slot - here - 1 if slot > here else slot - here
    for _ in range(abs(steps)):
        edit = move(edit.text, edit.start, 1 if steps > 0 else -1)
    return edit


def remove(text: str, pos: int) -> Edit:
    i = _block_at(text, pos)
    if i is None:
        return Edit(text, pos, pos)
    a, b, _n, _p = _blocks(text)[i]
    before, after = text[:a].rstrip("\n"), text[b:].lstrip("\n")
    lead = "\n\n" if before and after else ""
    return Edit(before + lead + after, len(before), len(before))
