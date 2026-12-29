"""Checks a book before export, and an EPUB file after it, against the rules readers rely on.

This covers the common EPUB 3 problems. It is not a full EPUBCheck run.
"""

from __future__ import annotations

import posixpath
import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from . import matter
from .book import Book, chapter_labels
from .convert import ImageRegistry, chapter_body
from .epub import chapter_links

ERROR = "error"
WARNING = "warning"

RECOMMENDED_COVER = (1600, 2560)
_LANG = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*$")

NS = {
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "c": "urn:oasis:names:tc:opendocument:xmlns:container",
    "x": "http://www.w3.org/1999/xhtml",
}


@dataclass(frozen=True)
class Issue:
    level: str
    message: str
    where: str = ""  # Chapter title or file name, empty for the whole book
    source: str = ""  # "EPUBCheck" for what the official checker found


def image_size(path: Path) -> tuple[int, int] | None:
    """Width and height of a PNG or JPEG file, read from its header."""
    try:
        with path.open("rb") as f:
            head = f.read(26)
            if head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR":
                return struct.unpack(">II", head[16:24])
            if not head.startswith(b"\xff\xd8"):
                return None
            f.seek(2)
            while True:
                marker = f.read(2)
                if len(marker) < 2 or marker[0] != 0xFF:
                    return None
                if marker[1] in (0xD8, 0x01) or 0xD0 <= marker[1] <= 0xD7:
                    continue
                length = struct.unpack(">H", f.read(2))[0]
                if marker[1] in (
                    0xC0,
                    0xC1,
                    0xC2,
                    0xC3,
                    0xC5,
                    0xC6,
                    0xC7,
                    0xC9,
                    0xCA,
                    0xCB,
                    0xCD,
                    0xCE,
                    0xCF,
                ):
                    h, w = struct.unpack(">xHH", f.read(5))
                    return w, h
                f.seek(length - 2, 1)
    except (OSError, struct.error):
        return None


def check_book(book: Book) -> list[Issue]:
    issues: list[Issue] = []
    add = issues.append

    if not book.chapters:
        add(Issue(ERROR, "The book has no chapters. Add or import a chapter."))
    if not book.title.strip():
        add(Issue(WARNING, "The book has no title. Readers will show “Untitled book”."))
    if not book.author.strip():
        add(Issue(WARNING, "The book has no author. Readers will show “Unknown”."))
    if not _LANG.match(book.language.strip()):
        add(
            Issue(
                ERROR, f"“{book.language}” isn't a language code. Use a code such as en or en-GB."
            )
        )

    if book.cover is None:
        pass  # The book gets the plain cover
    elif not book.cover.is_file():
        add(Issue(ERROR, f"Cover not found: {book.cover.name}. Choose the cover again."))
    elif book.cover.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        add(Issue(ERROR, "The cover must be a JPEG or PNG picture."))
    else:
        size = image_size(book.cover)
        if size is None:
            add(Issue(ERROR, f"Can't read the cover picture {book.cover.name}."))
        else:
            w, h = size
            rw, rh = RECOMMENDED_COVER
            if h < rh * 0.6:
                add(
                    Issue(
                        WARNING,
                        f"The cover is {w} × {h} px. Use at least {rw} × {rh} px so it "
                        "stays sharp.",
                    )
                )
            if w > h:
                add(
                    Issue(
                        WARNING,
                        f"The cover is landscape ({w} × {h} px). Book covers are "
                        "portrait, about 1 : 1.6.",
                    )
                )

    seen: dict[str, int] = {}
    images = ImageRegistry()
    link_map = chapter_links(book)
    labels = chapter_labels(book)
    for i, ch in enumerate(book.chapters):
        where = labels[i]
        if not ch.title.strip():
            noun = "section" if matter.is_section(ch) else "chapter"
            add(
                Issue(
                    WARNING,
                    f"This {noun} has no title. The contents list will show “{where}”.",
                    where,
                )
            )
        if matter.is_automatic(ch):
            if not matter.contents_entries(book):
                add(Issue(WARNING, "This page has no chapters to list.", where))
        elif matter.is_section(ch):  # Its own text is optional
            if matter.section_end(book.chapters, i) == i + 1:
                add(Issue(WARNING, "This section has no chapters.", where))
        elif not ch.text.strip():
            page = matter.page_of(ch)
            if not page:
                message = "This chapter is empty."
            elif page.heading and ch.title.strip():
                message = "This page has a heading but no text."
            else:
                message = "This page is empty. Readers will see a blank page."
            add(Issue(WARNING, message, where))
        elif ch.kind == "title" and book.title.strip() and book.title.strip() not in ch.text:
            add(Issue(WARNING, "The title page doesn't show the book's title.", where))
        key = ch.title.strip().lower()
        if key and key in seen:
            add(Issue(WARNING, f"Same title as chapter {seen[key] + 1}.", where))
        seen.setdefault(key, i)
        for note in chapter_body(ch, images=images, link_map=link_map).notes:
            add(Issue(WARNING, note, where))
    for asset in images.assets.values():
        size = asset.source.stat().st_size
        if size > 5_000_000:
            add(
                Issue(
                    WARNING,
                    f"{asset.source.name} is {size / 1e6:.1f} MB. Some readers are "
                    "slow with pictures over 5 MB.",
                )
            )
    return issues


def check_epub(path: Path) -> list[Issue]:
    """Structural checks on a finished EPUB file."""
    issues: list[Issue] = []

    def err(message: str, where: str = "") -> None:
        issues.append(Issue(ERROR, message, where))

    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return [Issue(ERROR, f"{path.name} isn't a readable EPUB (ZIP) file.")]
    with zf:
        infos = zf.infolist()
        names = set(zf.namelist())
        if not infos or infos[0].filename != "mimetype":
            err("The mimetype file must come first in the EPUB.")
        elif infos[0].compress_type != zipfile.ZIP_STORED:
            err("The mimetype file must not be compressed.")
        elif zf.read("mimetype") != b"application/epub+zip":
            err("The mimetype file has the wrong content.")

        try:
            container = ET.fromstring(zf.read("META-INF/container.xml"))
            rootfile = container.find(".//c:rootfile", NS)
            opf_path = rootfile.get("full-path") if rootfile is not None else None
        except (KeyError, ET.ParseError):
            opf_path = None
        if not opf_path or opf_path not in names:
            err("META-INF/container.xml doesn't point to the package file.")
            return issues

        try:
            opf = ET.fromstring(zf.read(opf_path))
        except ET.ParseError as exc:
            err(f"The package file isn't valid XML: {exc}.", opf_path)
            return issues
        base = posixpath.dirname(opf_path)
        meta = opf.find("opf:metadata", NS)
        for tag, label in (
            ("dc:identifier", "identifier"),
            ("dc:title", "title"),
            ("dc:language", "language"),
        ):
            node = meta.find(tag, NS) if meta is not None else None
            if node is None or not (node.text or "").strip():
                err(f"The package has no {label}.", opf_path)
        modified = (
            meta.find("opf:meta[@property='dcterms:modified']", NS) if meta is not None else None
        )
        if modified is None:
            err("The package has no modified date.", opf_path)

        manifest: dict[str, str] = {}
        has_nav = False
        for item in opf.iterfind("opf:manifest/opf:item", NS):
            href = posixpath.normpath(posixpath.join(base, unquote(item.get("href", ""))))
            manifest[item.get("id", "")] = href
            if href not in names:
                err(f"Listed in the manifest but missing: {href}.", opf_path)
            if "nav" in (item.get("properties") or "").split():
                has_nav = True
        if not has_nav:
            err("The book has no navigation document (table of contents).", opf_path)
        spine = list(opf.iterfind("opf:spine/opf:itemref", NS))
        if not spine:
            err("The reading order (spine) is empty.", opf_path)
        for ref in spine:
            if ref.get("idref") not in manifest:
                err(f"The reading order names a missing item: {ref.get('idref')}.", opf_path)

        for href in manifest.values():
            if not href.endswith(".xhtml") or href not in names:
                continue
            try:
                doc = ET.fromstring(zf.read(href))
            except ET.ParseError as exc:
                err(f"Not valid XHTML: {exc}.", href)
                continue
            folder = posixpath.dirname(href)
            for el in doc.iter():
                attr = (
                    "href"
                    if el.tag == f"{{{NS['x']}}}a"
                    else "src"
                    if el.tag == f"{{{NS['x']}}}img"
                    else None
                )
                value = el.get(attr) if attr else None
                if not value or value.startswith("#"):
                    continue
                parts = urlsplit(value)
                if parts.scheme:
                    continue
                target = posixpath.normpath(posixpath.join(folder, unquote(parts.path)))
                if target not in names:
                    err(f"Points to a missing file: {value}.", href)
    return issues
