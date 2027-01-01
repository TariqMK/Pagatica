"""End-to-end check of Pagatica: exports a made-up book through the app's --export mode and
checks the EPUB on disk (structure, chapters, cover, pictures, links, right-to-left), that source
files are never changed, and that failed exports leave existing files alone.

It only touches the copies it makes in the work folder. Standard library only, so it runs on any
test machine.

Usage:
  python scripts/check_e2e.py                                  # from source, in the repo root
  python scripts/check_e2e.py --app dist/Pagatica.app/Contents/MacOS/Pagatica
  python scripts/check_e2e.py --app Pagatica.exe --work C:\\Test\\e2e
"""

# Template from the tariq-project-standards skill (assets/check_e2e.py).
import argparse
import hashlib
import json
import shlex
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

# --- Fill in for this app -------------------------------------------------------
APP_NAME = "Pagatica"
CHAPTERS = {  # Made-up sample content, never real or personal data
    "01-arrival.md": "# Arrival\n\nThe ferry put Ada down at the end of the pier.\n\n"
    "See [the lamp room](02-the-lamp-room.md).\n\n* * *\n\n{: .center}\nKeep the light.\n\n"
    "A note.[^1]\n\n[^1]: The footnote.\n",
    "02-the-lamp-room.md": "# The lamp room\n\nThe stairs turned eleven times.\n\n"
    "![The lens](pictures/lens.png)\n",
    "03-low-tide.txt": "The sea drew back.\nStill low.\n\n* * *\n\nLater & <then>.\n",
}
# ----------------------------------------------------------

failures = []
OPF = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}


def check(name, ok, detail=""):
    """Print PASS or FAIL for one step and remember failures."""
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def make_work_folder(path):
    """A new temporary folder, or the given one only if new or empty, so real files are safe."""
    if path is None:
        return Path(tempfile.mkdtemp(prefix="check_e2e_"))
    work = Path(path)
    if work.exists() and any(work.iterdir()):
        sys.exit(f"Work folder must be new or empty: {work}")
    work.mkdir(parents=True, exist_ok=True)
    return work


def png(path, width, height, rgb=(30, 60, 80)):
    """Writes a plain-colour PNG with the standard library only."""
    row = b"\x00" + bytes(rgb) * width
    raw = zlib.compress(row * height, 9)

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    )


def project(path, chapters, language="en-GB", cover="cover.png", font=""):
    data = {
        "format": "pagatica-project",
        "version": 1,
        "book": {
            "title": "The Harbour Keeper",
            "author": "Mara Ellison",
            "language": language,
            "publisher": "",
            "description": "A made-up test book.",
            "cover": cover,
            "style": "classic",
            "font": font,
            "identifier": "urn:uuid:00000000-0000-4000-8000-000000000001",
        },
        "chapters": chapters,
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def run(app, *args):
    result = subprocess.run(app + list(args), capture_output=True, text=True, timeout=300)
    return result.returncode, (result.stdout or "") + (result.stderr or "")


parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--app", help="Command that starts Pagatica; default runs it from source")
parser.add_argument("--work", help="New or empty work folder; default is a new temporary folder")
args = parser.parse_args()
app = (
    shlex.split(args.app, posix=not sys.platform.startswith("win"))
    if args.app
    else [sys.executable, "-m", "pagatica"]
)

work = make_work_folder(args.work)
print(f"Work folder: {work}")

# --- App checks -------------------------------------------------------
(work / "pictures").mkdir()
png(work / "pictures" / "lens.png", 40, 30, (220, 190, 90))
png(work / "cover.png", 1600, 2560)
chapters = []
for name, text in CHAPTERS.items():
    (work / name).write_text(text, encoding="utf-8")
    title = text.split("\n", 1)[0].lstrip("# ") if name.endswith(".md") else "Low tide"
    body = text.split("\n", 2)[2] if name.endswith(".md") else text
    chapters.append(
        {
            "id": name,
            "title": title,
            "format": "markdown" if name.endswith(".md") else "text",
            "base_dir": ".",
            "source_name": name,
            "text": body,
        }
    )
book = work / "book.pagatica"
project(book, chapters)
sources = {p: sha(p) for p in work.rglob("*") if p.is_file()}

out = work / "The Harbour Keeper.epub"
code, output = run(app, "--export", str(book), str(out))
check("Export succeeds", code == 0 and out.is_file(), f"exit {code}: {output.strip()}")

if out.is_file():
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        first = zf.infolist()[0]
        check(
            "mimetype is first and stored",
            first.filename == "mimetype" and first.compress_type == zipfile.ZIP_STORED,
        )
        opf = ET.fromstring(zf.read("OEBPS/content.opf"))
        check(
            "Title, author and language in the package",
            opf.findtext(".//dc:title", namespaces=OPF) == "The Harbour Keeper"
            and opf.findtext(".//dc:creator", namespaces=OPF) == "Mara Ellison"
            and opf.findtext(".//dc:language", namespaces=OPF) == "en-GB",
        )
        spine = [r.get("idref") for r in opf.iterfind(".//opf:spine/opf:itemref", OPF)]
        check(
            "Cover first, then 3 chapters in order", spine == ["cover", "ch1", "ch2", "ch3"], spine
        )
        check(
            "Cover picture included",
            "OEBPS/images/cover.png" in names
            and zf.read("OEBPS/images/cover.png") == (work / "cover.png").read_bytes(),
        )
        check("Chapter picture included", "OEBPS/images/img-001.png" in names)
        xhtml_ok = True
        for n in names:
            if n.endswith(".xhtml"):
                try:
                    ET.fromstring(zf.read(n))
                except ET.ParseError as exc:
                    xhtml_ok = False
                    print(f"  {n}: {exc}")
        check("Every page is well-formed XHTML", xhtml_ok)
        ch1 = zf.read("OEBPS/ch001.xhtml").decode()
        check("Link between files points to the chapter", 'href="ch002.xhtml"' in ch1)
        check(
            "Footnote at the end of the chapter, with a link back",
            '<section class="notes">' in ch1
            and 'href="#fn-1"' in ch1
            and 'href="#fnref-1"' in ch1
            and "noteref" not in ch1,
        )
        check("Centred paragraph is centred", 'class="align-center first">Keep the light.<' in ch1)
        ch3 = zf.read("OEBPS/ch003.xhtml").decode()
        check(
            "Plain text escaped and split into paragraphs",
            "Later &amp; &lt;then&gt;." in ch3 and "<hr/>" in ch3,
        )
        check(
            "Contents lists every chapter", zf.read("OEBPS/nav.xhtml").decode().count("<li>") == 3
        )

# Exit 0 is clean, 2 is messages. From source, EPUBCheck may not be packed yet (exit 1).
code, output = run(app, "--epubcheck", str(out))
if not args.app and "isn't part of this copy" in output:
    print("SKIP EPUBCheck: run scripts/bundle_tools.py first")
else:
    check("EPUBCheck finds nothing in the book", code == 0, f"exit {code}: {output.strip()}")

check("Source files unchanged", all(sha(p) == h for p, h in sources.items()))

code, _ = run(app, "--export", str(book), str(out))
check(
    "Export again replaces the file",
    code == 0 and out.is_file() and out.read_bytes()[:4] == b"PK\x03\x04",
)
check("No partial files left behind", not list(work.glob(".*.part")))

broken = work / "broken.pagatica"
broken.write_text("{not json", encoding="utf-8")
before = out.read_bytes() if out.is_file() else b""
code, output = run(app, "--export", str(broken), str(out))
# A windowed Windows build prints nothing, so only the exit code is checked.
check("Damaged project is refused", code == 1, f"exit {code}")
check("Failed export leaves the existing EPUB alone", out.read_bytes() == before)
check("Damaged project file left as it was", broken.read_text(encoding="utf-8") == "{not json")

empty = work / "empty.pagatica"
project(empty, [])
code, _ = run(app, "--export", str(empty), str(work / "empty.epub"))
check("Book with no chapters is refused", code == 1 and not (work / "empty.epub").exists())

rtl = work / "rtl.pagatica"
project(rtl, chapters[:1], language="ur")
code, _ = run(app, "--export", str(rtl), str(work / "rtl.epub"))
if (work / "rtl.epub").is_file():
    with zipfile.ZipFile(work / "rtl.epub") as zf:
        check(
            "Urdu book reads right to left",
            'page-progression-direction="rtl"' in zf.read("OEBPS/content.opf").decode(),
        )
else:
    check("Urdu book reads right to left", False, f"exit {code}")

plain = work / "plain.pagatica"
project(plain, chapters, cover=None)
code, _ = run(app, "--export", str(plain), str(work / "plain.epub"))
if (work / "plain.epub").is_file():
    with zipfile.ZipFile(work / "plain.epub") as zf:
        picture = "OEBPS/images/cover.png"
        size = zf.read(picture)[16:24] if picture in zf.namelist() else b""
    check(
        "Book without a cover picture gets a plain cover",
        code == 0 and size == struct.pack(">II", 1600, 2560),
        f"exit {code}",
    )
else:
    check("Book without a cover picture gets a plain cover", False, f"exit {code}")

fonted = work / "font.pagatica"
project(fonted, chapters, font="opendyslexic")
code, _ = run(app, "--export", str(fonted), str(work / "font.epub"))
if (work / "font.epub").is_file():
    with zipfile.ZipFile(work / "font.epub") as zf:
        names = zf.namelist()
        css = zf.read("OEBPS/style.css").decode()
    check(
        "Chosen font is embedded from the bundled files",
        "OEBPS/fonts/opendyslexic-Regular.otf" in names and '"OpenDyslexic"' in css,
        f"exit {code}",
    )
else:
    check("Chosen font is embedded from the bundled files", False, f"exit {code}")

pages = work / "pages.pagatica"
kinds = ("title", "copyright", "dedication", "afterword", "about")
extra = [
    {"id": k, "title": k, "format": "markdown", "base_dir": ".", "text": "# A page", "kind": k}
    for k in kinds
]
project(pages, extra[:3] + chapters + extra[3:])
code, _ = run(app, "--export", str(pages), str(work / "pages.epub"))
if (work / "pages.epub").is_file():
    with zipfile.ZipFile(work / "pages.epub") as zf:
        first, last = (zf.read(f"OEBPS/ch00{n}.xhtml").decode() for n in (1, 8))
    check(
        "Front and back matter pages are marked",
        'epub:type="titlepage"' in first and 'epub:type="backmatter"' in last,
    )
else:
    check("Front and back matter pages are marked", False, f"exit {code}")
# ----------------------------------------------------------

print(f"RESULT: {'FAIL' if failures else 'PASS'} ({len(failures)} failed)")
sys.exit(1 if failures else 0)
