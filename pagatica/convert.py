"""Turns a chapter's Markdown or plain text into well-formed XHTML for the EPUB and the preview."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import markdown

from .book import MARKDOWN, Chapter

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
}

ALLOWED = {
    "a", "abbr", "b", "blockquote", "br", "caption", "cite", "code", "dd", "del", "dfn", "div",
    "dl", "dt", "em", "figcaption", "figure", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i",
    "img", "ins", "kbd", "li", "mark", "ol", "p", "pre", "q", "s", "samp", "section", "small",
    "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "u",
    "ul", "var",
}  # fmt: skip
VOID = {"br", "hr", "img"}
DROP_WITH_CONTENT = {
    "script",
    "style",
    "iframe",
    "object",
    "embed",
    "form",
    "head",
    "title",
    "noscript",
    "template",
    "svg",
    "math",
    "button",
    "select",
    "textarea",
}
ATTRIBUTES = {
    "id",
    "class",
    "href",
    "src",
    "alt",
    "title",
    "colspan",
    "rowspan",
    "lang",
    "dir",
    "start",
    "role",
    "style",
    "width",
    "height",
}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Characters XML 1.0 does not allow, even escaped.
_XML_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


@dataclass
class ImageAsset:
    source: Path
    target: str  # Path inside the EPUB's content folder, such as images/img-001.png
    media_type: str


@dataclass
class ImageRegistry:
    """Gives each picture used in the book one file name inside the EPUB."""

    assets: dict[Path, ImageAsset] = field(default_factory=dict)

    def add(self, source: Path) -> ImageAsset:
        key = source.resolve()
        if key not in self.assets:
            suffix = source.suffix.lower()
            ext = ".jpg" if suffix == ".jpeg" else suffix
            target = f"images/img-{len(self.assets) + 1:03d}{ext}"
            self.assets[key] = ImageAsset(key, target, IMAGE_TYPES[suffix])
        return self.assets[key]


@dataclass
class Converted:
    html: str
    notes: list[str] = field(default_factory=list)


def _escape(text: str) -> str:
    return _XML_BAD.sub("", html.escape(text, quote=False))


def _escape_attr(text: str) -> str:
    return _XML_BAD.sub("", html.escape(text, quote=True))


class _XHTMLWriter(HTMLParser):
    """Rebuilds HTML as well-formed XHTML.

    It closes open tags, drops unsafe parts, and fixes links and pictures.
    """

    def __init__(self, resolve_href, resolve_src):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.skip = 0
        self.resolve_href = resolve_href
        self.resolve_src = resolve_src
        self.after_break = True  # The next paragraph follows a heading or starts the chapter.

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, closed=False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, closed=True)

    def _start(self, tag, attrs, closed):
        if self.skip or tag in DROP_WITH_CONTENT:
            if tag in DROP_WITH_CONTENT and not closed and tag not in VOID:
                self.skip += 1
            return
        if tag not in ALLOWED:
            return
        kept: dict[str, str] = {}
        for name, value in attrs:
            name = name.lower()
            if name in ATTRIBUTES and value is not None and not name.startswith("on"):
                kept[name] = value
        if tag == "a" and "href" in kept:
            href = self.resolve_href(kept["href"])
            if href is None:
                del kept["href"]
            else:
                kept["href"] = href
        if tag == "img":
            src = self.resolve_src(kept.get("src", ""))
            if src is None:
                alt = kept.get("alt", "").strip()
                if alt:
                    self.out.append(f'<span class="missing-image">[{_escape(alt)}]</span>')
                return
            kept["src"] = src
            kept.setdefault("alt", "")
        if tag == "p":
            if self.after_break and "class" not in kept:
                kept["class"] = "first"
            self.after_break = False
        elif tag in HEADINGS or tag == "hr":
            self.after_break = True
        attr_text = "".join(f' {k}="{_escape_attr(v)}"' for k, v in kept.items())
        if tag in VOID:
            self.out.append(f"<{tag}{attr_text}/>")
            return
        self.out.append(f"<{tag}{attr_text}>")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.skip:
            if tag in DROP_WITH_CONTENT:
                self.skip -= 1
            return
        if tag in VOID or tag not in self.stack:
            return
        while self.stack:
            open_tag = self.stack.pop()
            self.out.append(f"</{open_tag}>")
            if open_tag == tag:
                break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(_escape(data))

    def close_all(self) -> str:
        self.close()
        while self.stack:
            self.out.append(f"</{self.stack.pop()}>")
        return "".join(self.out)


def _markdown_to_html(text: str) -> str:
    md = markdown.Markdown(
        extensions=["extra", "sane_lists", "smarty"],
        extension_configs={"extra": {"footnotes": {"SEPARATOR": "-", "BACKLINK_TEXT": "↩︎"}}},
        output_format="xhtml",
    )
    return md.convert(text)


_SCENE_BREAK = re.compile(r"^\s*(?:\*\s*\*\s*\*[\s*]*|#|~{3,}|-{3,})\s*$")


def _text_to_html(text: str) -> str:
    """Plain text: blank lines separate paragraphs; '* * *' or '#' alone is a scene break."""
    parts = []
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block.strip():
            continue
        if _SCENE_BREAK.match(block):
            parts.append("<hr/>")
            continue
        joined = " ".join(line.strip() for line in block.splitlines())
        parts.append(f"<p>{html.escape(joined, quote=False)}</p>")
    return "\n".join(parts)


def chapter_body(
    chapter: Chapter,
    *,
    images: ImageRegistry | None = None,
    link_map: dict[str, str] | None = None,
    preview: bool = False,
) -> Converted:
    """The chapter as an XHTML body fragment, with its title as a heading.

    images: collects pictures for the EPUB (paths become images/...). In preview mode pictures
    point at the files on disk instead. link_map: source file name -> chapter file in the EPUB.
    """
    notes: list[str] = []
    link_map = link_map or {}

    raw = (
        _markdown_to_html(chapter.text)
        if chapter.format == MARKDOWN
        else _text_to_html(chapter.text)
    )

    def resolve_href(href: str) -> str | None:
        href = href.strip()
        parts = urlsplit(href)
        if href.startswith("#"):
            return href
        if parts.scheme in ("http", "https", "mailto"):
            return href
        if parts.scheme:
            return None
        if preview:
            return href
        linked = Path(unquote(parts.path))
        target = link_map.get(linked.name) or link_map.get(linked.stem)
        if target:
            return target + (f"#{parts.fragment}" if parts.fragment else "")
        notes.append(f"Link to “{unquote(parts.path)}” doesn’t lead to a chapter in this book.")
        return None

    def resolve_src(src: str) -> str | None:
        src = src.strip()
        parts = urlsplit(src)
        if parts.scheme in ("http", "https"):
            notes.append(f"Picture from the web left out: {src}. Save it and link the file.")
            return None
        if parts.scheme and parts.scheme != "file" or not src:
            return None
        path = Path(unquote(parts.path))
        if not path.is_absolute():
            if chapter.base_dir is None:
                notes.append(f"Picture not found: {path.name}. Save the project first.")
                return None
            path = chapter.base_dir / path
        if path.suffix.lower() not in IMAGE_TYPES:
            notes.append(f"Picture type not supported: {path.name}. Use JPEG, PNG, GIF or SVG.")
            return None
        if not path.is_file():
            notes.append(f"Picture not found: {path.name}.")
            return None
        if preview:
            return path.resolve().as_uri()
        assert images is not None
        return images.add(path).target

    writer = _XHTMLWriter(resolve_href, resolve_src)
    title = chapter.title.strip()
    writer.feed(raw)
    body = writer.close_all().strip()
    if title and not re.match(r"<h1[\s>]", body):
        body = f'<h1 class="chapter-title">{_escape(title)}</h1>\n{body}'
    return Converted(body, notes)
