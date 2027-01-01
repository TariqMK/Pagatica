"""Writes a Book as an EPUB 3 file (with an EPUB 2 table of contents for older readers)."""

from __future__ import annotations

import os
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import matter, symbols
from .book import Book, chapter_labels
from .convert import IMAGE_TYPES, ImageRegistry, _escape, _escape_attr, chapter_body, nested_items
from .fonts import MEDIA_TYPES, VARIANT_CSS, get_font, variants_used
from .styles import CONTENTS_CSS, epub_css, section_css

CONTENT = "OEBPS"

CONTAINER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""


class ExportCancelled(Exception):
    pass


class ExportError(Exception):
    """A failure the user can act on. The message is shown as is."""


@dataclass
class ExportResult:
    path: Path
    chapters: int
    images: int
    size: int
    notes: list[str] = field(default_factory=list)


# progress(done, total, what) returns False to cancel.
Progress = Callable[[int, int, str], bool]


def chapter_file(index: int) -> str:
    return f"ch{index + 1:03d}.xhtml"


def chapter_links(book: Book) -> dict[str, str]:
    """Imported file name (and name without extension) -> that chapter's file in the EPUB."""
    links: dict[str, str] = {}
    for i, ch in enumerate(book.chapters):
        if ch.source_name:
            links.setdefault(ch.source_name, chapter_file(i))
            links.setdefault(Path(ch.source_name).stem, chapter_file(i))
    return links


RTL_LANGUAGES = {"ar", "he", "fa", "ur", "yi", "ps", "sd", "ug", "dv", "ckb"}


def is_rtl(lang: str) -> bool:
    return lang.split("-")[0].lower() in RTL_LANGUAGES


def _page(title: str, lang: str, body: str, extra_ns: str = "") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"'
        f'{extra_ns} xml:lang="{_escape_attr(lang)}" lang="{_escape_attr(lang)}"'
        f"{' dir="rtl"' if is_rtl(lang) else ''}>\n"
        f'<head>\n<meta charset="utf-8"/>\n<title>{_escape(title)}</title>\n'
        '<link rel="stylesheet" type="text/css" href="style.css"/>\n</head>\n'
        f"<body>\n{body}\n</body>\n</html>\n"
    )


def _cover_media_type(path: Path) -> str | None:
    t = IMAGE_TYPES.get(path.suffix.lower())
    return t if t in ("image/jpeg", "image/png") else None


def build_files(
    book: Book, progress: Progress | None = None, plain_cover: bytes | None = None
) -> tuple[dict[str, bytes], list]:
    """Returns {path in zip: bytes} in writing order (mimetype first), plus notes."""
    notes: list[str] = []
    lang = book.language.strip() or "en"
    title = book.display_title()
    images = ImageRegistry()
    total = len(book.chapters) + 2

    def step(done: int, what: str) -> None:
        if progress and progress(done, total, what) is False:
            raise ExportCancelled()

    link_map = chapter_links(book)
    labels = chapter_labels(book)
    inside = matter.inside_section(book.chapters)
    contents = [(chapter_file(i), name, inside[i]) for i, name in matter.contents_entries(book)]
    files: dict[str, bytes] = {
        "mimetype": b"application/epub+zip",
        "META-INF/container.xml": CONTAINER_XML.encode(),
    }
    content: dict[str, bytes] = {}

    for i, ch in enumerate(book.chapters):
        step(i, f"Chapter {i + 1}: {ch.title}")
        converted = chapter_body(ch, images=images, link_map=link_map, contents=contents)
        notes.extend(f"{ch.title}: {n}" for n in converted.notes)
        page = matter.page_of(ch)
        kind = page.epub_type if page else "chapter"
        style = f' class="matter{" centred" if page.centred else ""}"' if page else ""
        if matter.is_section(ch):
            kind, style = "part", ' class="part"'
        body = f'<section epub:type="{kind}" id="c{i + 1}"{style}>\n{converted.html}\n</section>'
        content[chapter_file(i)] = _page(ch.title or title, lang, body).encode()

    step(len(book.chapters), "Pictures and cover")
    manifest: list[str] = []
    spine: list[str] = []
    cover_id = None
    cover: tuple[str, bytes] | None = None
    if book.cover:
        media = _cover_media_type(book.cover)
        if not book.cover.is_file():
            notes.append(f"Cover not found: {book.cover.name}. The book has no cover.")
        elif not media:
            notes.append("Cover must be a JPEG or PNG picture. The book has no cover.")
        else:
            cover = media, book.cover.read_bytes()
    elif plain_cover:
        cover = "image/png", plain_cover
    if cover:
        media, picture = cover
        ext = ".jpg" if media == "image/jpeg" else ".png"
        content[f"images/cover{ext}"] = picture
        cover_id = "cover-image"
        manifest.append(
            f'<item id="cover-image" href="images/cover{ext}" media-type="{media}" '
            'properties="cover-image"/>'
        )
        cover_body = (
            f'<section class="cover" epub:type="cover">'
            f'<img src="images/cover{ext}" alt="{_escape_attr(title)}"/></section>'
        )
        page = _page(title, lang, cover_body).replace("<html ", '<html class="cover" ', 1)
        content["cover.xhtml"] = page.encode()
        manifest.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="cover" linear="yes"/>')

    for asset in images.assets.values():
        try:
            content[asset.target] = asset.source.read_bytes()
        except OSError as exc:
            name = asset.source.name
            raise ExportError(f"Can't read the picture {name}: {exc.strerror}.") from exc
        n = asset.target.split("-")[-1].split(".")[0]
        manifest.append(
            f'<item id="img-{n}" href="{asset.target}" media-type="{asset.media_type}"/>'
        )

    step(len(book.chapters) + 1, "Table of contents")
    links = [f'<a href="{chapter_file(i)}">{_escape(name)}</a>' for i, name in enumerate(labels)]
    nav_items = nested_items(links, inside, "ol")
    nav_body = (
        f'<nav epub:type="toc" id="toc" role="doc-toc">\n<h1>Contents</h1>\n<ol>\n{nav_items}\n'
        "</ol>\n</nav>"
    )
    content["nav.xhtml"] = _page(title, lang, nav_body).encode()
    font_faces = ""
    font = get_font(book.font)
    if font:
        pages = [content[chapter_file(i)].decode() for i in range(len(book.chapters))]
        for variant in variants_used(pages):
            path = font.file(variant)
            href = f"fonts/{font.key}-{variant}{path.suffix}"
            try:
                content[href] = path.read_bytes()
            except OSError as exc:
                raise ExportError(f"Can't read the font {font.name}: {exc.strerror}.") from exc
            manifest.append(
                f'<item id="font-{variant.lower()}" href="{href}" '
                f'media-type="{MEDIA_TYPES[path.suffix]}"/>'
            )
            weight, style = VARIANT_CSS[variant]
            font_faces += (
                f'@font-face {{ font-family: "{font.name}"; font-weight: {weight}; '
                f'font-style: {style}; src: url("{href}"); }}\n'
            )
    pages = [data.decode() for name, data in content.items() if name.endswith(".xhtml")]
    with_symbols = symbols.need_font(pages)
    if with_symbols:
        try:
            content["fonts/symbols.ttf"] = symbols.font_file().read_bytes()
        except OSError as exc:
            raise ExportError(f"Can't read the symbol font: {exc.strerror}.") from exc
        manifest.append('<item id="font-symbols" href="fonts/symbols.ttf" media-type="font/ttf"/>')
        font_faces += (
            f'@font-face {{ font-family: "{symbols.FONT_NAME}"; font-weight: normal; '
            'font-style: normal; src: url("fonts/symbols.ttf"); }\n'
        )
    css = epub_css(book.style, font, book.layout, is_rtl(lang), with_symbols)
    if any(matter.is_automatic(ch) for ch in book.chapters):
        css += CONTENTS_CSS
    if any(matter.is_section(ch) for ch in book.chapters):
        css += section_css(is_rtl(lang))
    content["style.css"] = (css + font_faces).encode()
    content["toc.ncx"] = _ncx(book, title).encode()

    manifest[:0] = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="css" href="style.css" media-type="text/css"/>',
    ]
    for i, _ch in enumerate(book.chapters):
        manifest.append(
            f'<item id="ch{i + 1}" href="{chapter_file(i)}" media-type="application/xhtml+xml"/>'
        )
        spine.append(f'<itemref idref="ch{i + 1}"/>')

    content["content.opf"] = _opf(book, title, lang, manifest, spine, cover_id).encode()
    for name in ("content.opf", "nav.xhtml", "toc.ncx", "style.css"):
        files[f"{CONTENT}/{name}"] = content.pop(name)
    for name, data in content.items():
        files[f"{CONTENT}/{name}"] = data
    return files, notes


def _opf(book: Book, title: str, lang: str, manifest, spine, cover_id) -> str:
    modified = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = [
        f'<dc:identifier id="book-id">{_escape(book.identifier)}</dc:identifier>',
        f"<dc:title>{_escape(title)}</dc:title>",
        f"<dc:language>{_escape(lang)}</dc:language>",
        f'<meta property="dcterms:modified">{modified}</meta>',
    ]
    if book.subtitle.strip():
        meta[1:2] = [
            f'<dc:title id="title">{_escape(title)}</dc:title>',
            '<meta refines="#title" property="title-type">main</meta>',
            '<meta refines="#title" property="display-seq">1</meta>',
            f'<dc:title id="subtitle">{_escape(book.subtitle.strip())}</dc:title>',
            '<meta refines="#subtitle" property="title-type">subtitle</meta>',
            '<meta refines="#subtitle" property="display-seq">2</meta>',
        ]
    for i, name in enumerate(a.strip() for a in book.author.split(";") if a.strip()):
        meta.append(f'<dc:creator id="creator{i + 1}">{_escape(name)}</dc:creator>')
        meta.append(
            f'<meta refines="#creator{i + 1}" property="role" scheme="marc:relators">aut</meta>'
        )
    if book.publisher.strip():
        meta.append(f"<dc:publisher>{_escape(book.publisher.strip())}</dc:publisher>")
    if book.description.strip():
        meta.append(f"<dc:description>{_escape(book.description.strip())}</dc:description>")
    if cover_id:
        meta.append(f'<meta name="cover" content="{cover_id}"/>')
    nl = "\n    "
    direction = ' page-progression-direction="rtl"' if is_rtl(lang) else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
        f'unique-identifier="book-id" xml:lang="{_escape_attr(lang)}">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f"    {nl.join(meta)}\n  </metadata>\n"
        f"  <manifest>\n    {nl.join(manifest)}\n  </manifest>\n"
        f'  <spine toc="ncx"{direction}>\n    {nl.join(spine)}\n  </spine>\n'
        "</package>\n"
    )


def _ncx(book: Book, title: str) -> str:
    labels = chapter_labels(book)

    def point(i: int, within: list[int]) -> str:
        inner = "".join(f"\n  {point(j, [])}" for j in within)
        return (
            f'    <navPoint id="np{i + 1}" playOrder="{i + 1}">'
            f"<navLabel><text>{_escape(labels[i])}</text></navLabel>"
            f'<content src="{chapter_file(i)}"/>{inner}</navPoint>'
        )

    groups = matter.grouped(list(range(len(labels))), matter.inside_section(book.chapters))
    points = "\n".join(point(i, within) for i, within in groups)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        f'  <head><meta name="dtb:uid" content="{_escape_attr(book.identifier)}"/></head>\n'
        f"  <docTitle><text>{_escape(title)}</text></docTitle>\n"
        f"  <navMap>\n{points}\n  </navMap>\n</ncx>\n"
    )


def write_epub(
    book: Book,
    path: Path,
    progress: Progress | None = None,
    plain_cover: bytes | None = None,
) -> ExportResult:
    """Builds the book into a temporary file beside the target, then moves it into place.

    plain_cover is a PNG used when the book has no cover picture of its own (ui/plain_cover.py).
    A cancelled or failed export leaves nothing behind and never touches an existing file.
    """
    if not book.chapters:
        raise ExportError("The book has no chapters. Add or import a chapter first.")
    files, notes = build_files(book, progress, plain_cover)
    tmp = path.with_name(f".{path.name}.part")
    try:
        with zipfile.ZipFile(tmp, "w") as zf:
            for name, data in files.items():
                method = zipfile.ZIP_STORED if name == "mimetype" else zipfile.ZIP_DEFLATED
                info = zipfile.ZipInfo(name, date_time=datetime.now().timetuple()[:6])
                info.compress_type = method
                info.external_attr = 0o644 << 16
                zf.writestr(info, data)
        os.replace(tmp, path)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise ExportError(f"Can't write {path.name}: {exc.strerror or exc}.") from exc
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    images = sum(1 for n in files if n.startswith(f"{CONTENT}/images/img-"))
    return ExportResult(
        path, sum(not c.kind for c in book.chapters), images, path.stat().st_size, notes
    )
