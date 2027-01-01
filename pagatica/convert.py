"""Turns a chapter's Markdown or plain text into well-formed XHTML for the EPUB and the preview."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

import markdown
from markdown.blockprocessors import BlockProcessor
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor
from markdown.util import STX

from . import matter, pictures
from .book import MARKDOWN, Chapter
from .formatting import ALIGN_LINE, CENTER
from .pictures import IMAGE_TYPES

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

    def __init__(self, resolve_href, resolve_src, missing, on_drop, preview=False):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.stack: list[str] = []
        self.skip = 0
        self.resolve_href = resolve_href
        self.resolve_src = resolve_src
        self.missing = missing  # Alt text -> what to show in place of a picture
        self.on_drop = on_drop
        self.allowed = ATTRIBUTES | {"data-line"} if preview else ATTRIBUTES
        self.after_break = True  # The next paragraph follows a heading or starts the chapter.

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, closed=False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, closed=True)

    def _start(self, tag, attrs, closed):
        if self.skip or tag in DROP_WITH_CONTENT:
            if not self.skip:
                self.on_drop(tag)
            if tag in DROP_WITH_CONTENT and not closed and tag not in VOID:
                self.skip += 1
            return
        if tag not in ALLOWED:
            return
        kept: dict[str, str] = {}
        for name, value in attrs:
            name = name.lower()
            if name in self.allowed and value is not None and not name.startswith("on"):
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
                text = self.missing(kept.get("alt", "").strip())
                if text:
                    line = kept.get("data-line")
                    text = f'<span class="missing-image">[{_escape(text)}]</span>'
                    if line and line.isdigit():
                        text = f'<a class="missing-image" href="picture:{line}">{text}</a>'
                    self.out.append(text)
                return
            kept["src"] = src
            kept.setdefault("alt", "")
        if tag == "p":
            names = kept.get("class", "")
            if self.after_break and (not names or names.startswith("align-")):
                kept["class"] = f"{names} first".strip()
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


_PLACED = re.compile(r"<p(?P<p>(?: [^>]*)?)>\s*(?P<img><img [^>]*/>)\s*</p>")
GAP = 12  # Pixels between a side picture and the text in the preview
_NEXT_P = re.compile(r"\s*<p>")
_IMG = re.compile(r"<img [^>]*/>")
_ATTR = re.compile(r' ([\w-]+)="([^"]*)"')


def _img(attrs: dict[str, str]) -> str:
    return "<img" + "".join(f' {k}="{v}"' for k, v in attrs.items()) + "/>"


def _placement(attrs: dict[str, str]) -> tuple[str, int]:
    """Takes a placed picture's own attributes off and returns its position and width."""
    names = attrs.get("class", "").split()
    if "picture" not in names:
        return "", 0
    del attrs["class"]
    width = attrs.pop("width", "").rstrip("%")
    position = next((p for p in pictures.POSITIONS if p in names), pictures.CENTER)
    percent = int(width) if width.isdigit() else pictures.DEFAULT_WIDTH
    percent = max(pictures.MIN_WIDTH, min(pictures.MAX_WIDTH, percent))
    return position, pictures.MAX_WIDTH if position == pictures.FULL else percent


def _place_pictures(body: str, preview_width: int | None) -> str:
    """Turns placed pictures into figures: floated, centred or full width, with a caption.

    preview_width: the page's text width in pixels, for Qt, which has no figures or percentages.
    """

    def figure(m: re.Match) -> str:
        attrs = dict(_ATTR.findall(m["img"]))
        line = attrs.pop("data-line", None)
        position, percent = _placement(attrs)
        if not position and line is None:
            return m[0]
        caption = attrs.pop("title", "") if position else ""
        if preview_width is None:
            note = f"<figcaption>{caption}</figcaption>" if caption else ""
            return (
                f'<figure class="picture {position}" style="width: {percent}%">'
                f"{_img(attrs)}{note}</figure>"
            )
        if position:
            attrs["width"] = str(max(16, preview_width * percent // 100))
        img = _img(attrs)
        if line is not None:
            img = f'<a name="picture-{line}" href="picture:{line}">{img}</a>'
        if not position:
            return f"<p{m['p']}>{img}</p>"
        side = {pictures.LEFT: "left", pictures.RIGHT: "right"}.get(position)
        edge = 2 if caption else 6
        cell = (
            '<p class="first" align="center" '
            f'style="line-height: 100%; margin-top: 6px; margin-bottom: {edge}px">{img}</p>'
        )
        if caption:
            cell += f'<p class="caption" align="center">{caption}</p>'
        if not side:  # Qt centres a table off by half the page margin, so no table here
            return cell
        # An empty cell keeps the text off a picture at the side.
        cells = [f"<td>{cell}</td>", f'<td width="{GAP}"></td>']
        if position == pictures.RIGHT:
            cells.reverse()
        return (
            f'<table style="float: {side}" width="{int(attrs["width"]) + GAP}" '
            f'cellspacing="0" cellpadding="0" border="0"><tr>{"".join(cells)}</tr></table>'
        )

    def inline(m: re.Match) -> str:
        """A placed picture that shares its paragraph with text keeps only its size."""
        attrs = dict(_ATTR.findall(m[0]))
        attrs.pop("data-line", None)
        position, percent = _placement(attrs)
        if not position:
            return m[0]
        if preview_width is None:
            attrs["style"] = f"width: {percent}%"
        else:
            attrs["width"] = str(max(16, preview_width * percent // 100))
        return _img(attrs)

    out, pos = [], 0
    while m := _PLACED.search(body, pos):
        out.append(_IMG.sub(inline, body[pos : m.start()]))
        new, pos = figure(m), m.end()
        out.append(new)
        opens = (
            "first" in m["p"]
            and "picture" in dict(_ATTR.findall(m["img"])).get("class", "").split()
        )
        if opens and (n := _NEXT_P.match(body, pos)):
            # The chapter opens with a picture, so the paragraph after it is the first one.
            body = f'{body[: n.end() - 1]} class="first">{body[n.end() :]}'
    out.append(_IMG.sub(inline, body[pos:]))
    return "".join(out)


_NOTES = re.compile(r'<div class="footnote">\s*<hr/>\s*<ol>(.*?)</ol>\s*</div>', re.S)
_NOTE = re.compile(r'<li id="(fn-[^"]*)">')
_BACKLINK = re.compile(
    r'(?:&#160;|\xa0)?<a class="footnote-backref" href="#([^"]*)"[^>]*>[^<]*</a>'
)


def _number_backlinks(note: str) -> str:
    """Numbers the links back of a note used more than once, so they can be told apart."""
    first, *more = _BACKLINK.finditer(note)
    if not more:
        return note
    links = [m[0].removesuffix("</a>") + f"{n}</a>" for n, m in enumerate([first, *more], 1)]
    return note[: first.start()] + " ".join(links) + note[more[-1].end() :]


def _mark_footnotes(body: str, preview: bool, warnings: list[str]) -> str:
    """Puts the notes at the end of the chapter, under a line, each with a link back.

    They have no footnote or noteref tags. With those, some reading apps show the notes in a
    pop-up and leave them out of the page.
    """
    m = _NOTES.search(body)
    if not m:
        return body
    _before, *parts = _NOTE.split(m[1])
    notes = []
    for i in range(0, len(parts), 2):
        at, note = parts[i], parts[i + 1].strip().removesuffix("</li>").strip()
        number = i // 2 + 1
        if f'href="#{at}"' not in body:
            label = html.unescape(at.removeprefix("fn-"))
            warnings.append(f"Footnote [^{label}] has no number in the text.")
            note = _BACKLINK.sub("", note).replace("<p></p>", "")
        else:
            note = _number_backlinks(note)
        lead = f'<span class="note-number">{number}. </span>'
        note, found = re.subn(r"^<p(?: class=\"first\")?>", f'<p class="first">{lead}', note)
        if not found:
            note = f'<p class="first">{lead}</p>\n{note}'
        if preview:  # Qt finds a place in the page by the name of a link
            note = note.replace('<p class="first">', f'<p class="first"><a name="{at}"></a>', 1)
            notes.append(f'<div class="note">\n{note}\n</div>')
        else:
            notes.append(f'<div class="note" id="{at}">\n{note}\n</div>')
    inner = "\n".join(notes)
    if preview:  # With a class the line isn't taken for a scene break
        inner = f'<hr class="notes"/>\n{inner}'
    else:  # The line is the section's border, because an <hr> would get the scene break's look
        inner = f'<section class="notes">\n{inner}\n</section>'
    return f"{body[: m.start()]}{inner}{body[m.end() :]}"


_ALIGNED = {"p", "li", "dt", "dd", *HEADINGS}


def _align(elem: ElementTree.Element, name: str) -> None:
    """Sets the class on the parts that hold text: the book's own alignment is set on these too,
    so on a quote or a list it would not count."""
    for part in elem.iter():
        code = (part.text or "").startswith(STX)  # Stands for code or HTML, not a paragraph
        if part.tag in _ALIGNED and "align-" not in part.get("class", "") and not code:
            part.set("class", f"{part.get('class', '')} {name}".strip())


class _AlignBlocks(BlockProcessor):
    """Reads {: .center} on the line above a paragraph, heading, quote or list."""

    def _line(self, block: str):
        found = ALIGN_LINE.finditer(block)
        # Under a paragraph, with nothing after it, the line is the attr_list extension's.
        return next((m for m in found if not m.start() or block[m.end() :].strip()), None)

    def test(self, parent, block):
        return "{:" in block and self._line(block) is not None

    def run(self, parent, blocks):
        block = blocks.pop(0)
        m = self._line(block)
        if before := block[: m.start()].strip("\n"):
            self.parser.parseBlocks(parent, [before])
        rest = block[m.end() :].strip("\n")
        if not rest:
            while blocks and not blocks[0].strip():
                blocks.pop(0)
            if not blocks:
                return
            rest = blocks.pop(0).lstrip("\n")
        if self.test(parent, rest) and self._line(rest).start() == 0:
            blocks.insert(0, rest)  # Of two such lines, the last counts
            return
        inside = [rest]
        holder = ElementTree.Element("div")
        self.parser.parseBlocks(holder, inside)
        children = list(holder)
        parent.extend(children)
        if children:
            name = f"align-{m[1].replace('centre', CENTER)}"
            if children[0].tag in ("ul", "ol"):  # Items after a blank line are still to come
                children[0].set("data-align", name)
            else:
                _align(children[0], name)


class _AlignLists(Treeprocessor):
    def run(self, root):
        for elem in root.iter():
            if name := elem.attrib.pop("data-align", None):
                _align(elem, name)


class _Alignment(Extension):
    def extendMarkdown(self, md):  # noqa: N802
        md.parser.blockprocessors.register(_AlignBlocks(md.parser), "align", 78)
        md.treeprocessors.register(_AlignLists(md), "align", 30)


def _markdown_to_html(text: str) -> str:
    md = markdown.Markdown(
        extensions=["extra", "sane_lists", "smarty", _Alignment()],
        extension_configs={
            "extra": {
                "footnotes": {
                    "SEPARATOR": "-",
                    "BACKLINK_TEXT": "↩︎",
                    "USE_DEFINITION_ORDER": False,  # Numbered as they come in the text
                }
            }
        },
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


def nested_items(links: list[str], inside: list[bool], tag: str) -> str:
    """List items for these links. The links inside a section go in a list of their own."""
    items = []
    for link, within in matter.grouped(links, inside):
        inner = "\n".join(f"<li>{a}</li>" for a in within)
        items.append(
            f"<li>{link}\n<{tag}>\n{inner}\n</{tag}>\n</li>" if inner else f"<li>{link}</li>"
        )
    return "\n".join(items)


def _contents_page(chapter: Chapter, entries: list[tuple[str, str, bool]], preview: bool) -> str:
    title = chapter.title.strip()
    head = f'<h1 class="chapter-title">{_escape(title)}</h1>\n' if title else ""
    links = [f'<a href="{_escape_attr(at)}">{_escape(name)}</a>' for at, name, _in in entries]
    inside = [within for _at, _name, within in entries]
    if preview:  # Qt always draws a bullet beside a list item
        return head + "\n".join(
            f'<p class="contents{" inside" if within else ""}">{a}</p>'
            for a, within in zip(links, inside, strict=True)
        )
    items = nested_items(links, inside, "ul")
    return head + (f'<ul class="contents">\n{items}\n</ul>' if items else "")


def chapter_body(
    chapter: Chapter,
    *,
    images: ImageRegistry | None = None,
    link_map: dict[str, str] | None = None,
    preview: bool = False,
    preview_width: int = 400,
    contents: list[tuple[str, str, bool]] | None = None,
) -> Converted:
    """The chapter as an XHTML body fragment, with its title as a heading.

    images: collects pictures for the EPUB (paths become images/...). In preview mode pictures
    point at the files on disk instead, sized for a page preview_width pixels wide, and
    paragraphs carry pictures.MARK.
    link_map: source file name -> chapter file in the EPUB.
    contents: (address, name, inside a section) of each entry, for a page that lists the chapters.
    """
    if matter.is_automatic(chapter):
        return Converted(_contents_page(chapter, contents or [], preview), [])
    notes: list[str] = []
    link_map = link_map or {}

    raw = (
        _markdown_to_html(pictures.spaced(chapter.text, numbered=preview))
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
        if parts.scheme == "data":
            notes.append(
                "Picture embedded in the text left out. Save it as a file, then insert the file."
            )
            return None
        path = pictures.path_for(src, chapter.base_dir)
        if path is None:
            if not src:
                notes.append("A picture has no file.")
            elif parts.scheme:
                notes.append(f"Picture address not supported: {src[:80]}.")
            else:
                name = Path(unquote(parts.path)).name
                notes.append(f"Picture not found: {name}. Save the project first.")
            return None
        if path.suffix.lower() not in IMAGE_TYPES:
            notes.append(
                f"Picture type not supported: {path.name}. Use JPEG, PNG, GIF, SVG or WebP."
            )
            return None
        if not path.is_file():
            notes.append(f"Picture not found: {path.name}.")
            return None
        if preview:
            return path.resolve().as_uri()
        assert images is not None
        return images.add(path).target

    def missing(alt: str) -> str:
        return notes[-1] if preview and notes else alt  # resolve_src has just said why

    def on_drop(tag: str) -> None:
        note = "SVG code in the text left out. Save it as an .svg file, then insert the file."
        if tag == "svg" and note not in notes:
            notes.append(note)

    writer = _XHTMLWriter(resolve_href, resolve_src, missing, on_drop, preview)
    title = chapter.title.strip()
    writer.feed(raw)
    body = _place_pictures(writer.close_all().strip(), preview_width if preview else None)
    if chapter.format == MARKDOWN:
        body = _mark_footnotes(body, preview, notes)
    page = matter.page_of(chapter)
    if page and page.centred and preview:
        centre = 'style="text-align: center"'  # Wins over the book's own alignment
        body = re.sub(r'<p(?: class="first")?>', f'<p class="first" {centre}>', body)
        body = re.sub(r'<p class="(align-\w+)">', r'<p class="\1 first">', body)
        body = re.sub(r"<(h1|li)>", rf"<\1 {centre}>", body)
        body = body.replace("</p>", '</p><p class="first">&nbsp;</p>')
    if title and not (page and not page.heading) and not re.match(r"<h1[\s>]", body):
        body = f'<h1 class="chapter-title">{_escape(title)}</h1>\n{body}'
    if preview and matter.is_section(chapter):
        body = "<p>&#160;</p>" * 3 + re.sub("<h1", '<h1 style="text-align: center"', body, count=1)
    return Converted(body, notes)
