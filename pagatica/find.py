"""Find and replace in chapter text. Picture and link addresses are never matched, so a
replacement can't break them. No Qt here, so it is easy to test."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .book import MARKDOWN, Chapter
from .formatting import ALIGN_LINE

# The address in ](address "caption"), a picture's {.settings}, and bare web addresses.
_ADDRESS = re.compile(
    r"(?<=\]\()(?:<[^>\n]*>|[^\s)]+)|(?<=\))\{[^}\n]*\}|https?://[^\s)>]+|<[a-zA-Z/][^>\n]*>"
)


@dataclass(frozen=True)
class Query:
    text: str
    case: bool = False
    words: bool = False

    def pattern(self) -> re.Pattern | None:
        if not self.text:
            return None
        body = re.escape(self.text)
        # Straight and curly quotes match each other: writers type one and paste the other.
        body = re.sub(r"['‘’]", "['‘’]", body)
        body = re.sub(r'["“”]', '["“”]', body)
        if self.words:
            body = rf"(?<!\w){body}(?!\w)"
        return re.compile(body, 0 if self.case else re.IGNORECASE)


def matches(ch: Chapter, query: Query) -> list[tuple[int, int]]:
    pattern = query.pattern()
    if pattern is None:
        return []
    keep_out = []
    if ch.format == MARKDOWN:
        keep_out = sorted(m.span() for p in (_ADDRESS, ALIGN_LINE) for m in p.finditer(ch.text))
    found, k = [], 0
    for m in pattern.finditer(ch.text):
        a, b = m.span()
        while k < len(keep_out) and keep_out[k][1] <= a:
            k += 1
        if k == len(keep_out) or b <= keep_out[k][0]:
            found.append((a, b))
    return found


def replaced(ch: Chapter, query: Query, new: str) -> tuple[str, int]:
    """The chapter's text with every match replaced, and how many there were."""
    out, pos, spans = [], 0, matches(ch, query)
    for a, b in spans:
        out += [ch.text[pos:a], new]
        pos = b
    return "".join(out) + ch.text[pos:], len(spans)
