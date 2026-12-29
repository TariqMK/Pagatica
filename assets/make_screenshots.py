"""Retakes the README screenshots from the real app, in light and dark, with a made-up sample book.

Writes assets/screenshots/<view>-light.png and <view>-dark.png at 2x. Qt renders the window
itself, so no screen capture is used and the system title bar is left out. Works on Windows,
macOS and Linux. Run from the repo root: python assets/make_screenshots.py [--version v1.2.0]
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "screenshots"
SIZE = (1280, 800)
SCALE = 2

CHAPTERS = {
    "01-arrival.md": "# Arrival\n\nThe ferry put Ada down at the end of the stone pier just after "
    "four, when the light was already going. She had one suitcase and a letter from the harbour "
    "board, and she held the letter the whole way up the hill as if someone might ask to see "
    "it.\n\nThe keeper's cottage sat below the tower, white once and now the colour of old "
    "teeth. A key hung on a nail by the door. Nobody had thought to take it in.\n\n"
    "“You'll be the new one,” said a man mending nets by the slipway. He didn't look up. "
    "“The lamp's been dark three nights. Folk have noticed.”\n\n* * *\n\nInside, the kitchen "
    "smelled of paraffin and salt. On the table lay a logbook, open, the last entry in a careful "
    "hand: *Wind north-east, rising. Glass falling. All well.*",
    "02-the-lamp-room.md": "# The lamp room\n\nThe stairs turned eleven times before they "
    "reached the glass. Ada counted them every night, the way her father had, and every night "
    "she lost count somewhere around the seventh turn and had to trust her legs for the rest.\n\n"
    "At the top the lens[^1] waited under its canvas hood like a sleeping animal. She lifted the "
    "cover and the whole room filled with small rainbows, scattered across the walls and her "
    "hands and the brass of the rail.\n\nShe trimmed the wick. She wound the clockwork. She lit "
    "the lamp at **17:42**, exactly, and wrote it down.\n\n* * *\n\nFrom the top she could see "
    "the whole bay, and the lights of the town strung along it, and beyond them nothing at all."
    "\n\n[^1]: Ground in Paris, and older than the tower.",
    "03-low-tide.md": "# Low tide\n\nIn the mornings the sea drew back so far that the rocks "
    "below the tower stood up out of the water like the backs of whales.\n\n> If you are reading "
    "this, the lamp is lit again. Thank you.",
    "04-letters.md": "# Letters\n\nThe post came on Thursdays with the ferry. Most weeks there "
    "was nothing for the tower.\n\nSee [the harbour map](harbour-map.md).",
    "05-the-north-wind.md": "# The north wind\n\nIt came on the ninth night, as the logbook had "
    "promised.",
}

SECTIONS = [(1, "The dark season")]  # Place in the list, and title


def newest_tag() -> str | None:
    try:
        tags = subprocess.run(
            ["git", "tag", "--list", "v*"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return None
    plain = [t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
    return max(plain, key=lambda t: tuple(map(int, t[1:].split(".")))) if plain else None


def draw_cover(path: Path) -> None:
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter

    img = QImage(1600, 2560, QImage.Format.Format_RGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    sky = QLinearGradient(QPointF(0, 0), QPointF(0, 2560))
    sky.setColorAt(0, QColor("#16233a"))
    sky.setColorAt(0.65, QColor("#2c4560"))
    sky.setColorAt(1, QColor("#0f1826"))
    p.fillRect(img.rect(), sky)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#0b121d"))
    p.drawRect(QRectF(0, 1900, 1600, 660))
    p.setBrush(QColor(243, 217, 139, 50))
    p.drawPolygon([QPointF(800, 1100), QPointF(0, 900), QPointF(0, 1250)])
    p.setBrush(QColor("#e9e2cf"))
    p.drawRect(QRectF(740, 1150, 120, 760))
    p.setBrush(QColor("#b6463c"))
    for y in (1300, 1500, 1700):
        p.drawRect(QRectF(740, y, 120, 70))
    p.setBrush(QColor("#f3d98b"))
    p.drawRect(QRectF(745, 1060, 110, 90))
    p.setPen(QColor("#efe8d8"))
    font = QFont("Georgia")
    font.setPixelSize(150)
    p.setFont(font)
    p.drawText(
        QRectF(100, 260, 1400, 400),
        Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap,
        "The Harbour Keeper",
    )
    font.setPixelSize(70)
    p.setFont(font)
    p.drawText(QRectF(100, 660, 1400, 120), Qt.AlignmentFlag.AlignHCenter, "A novel")
    p.drawText(QRectF(100, 2250, 1400, 120), Qt.AlignmentFlag.AlignHCenter, "Mara Ellison")
    p.end()
    img.save(str(path), quality=88)


def render(widget, path: Path) -> None:
    from PySide6.QtGui import QPalette, QPixmap

    pm = QPixmap(widget.size() * SCALE)
    pm.setDevicePixelRatio(SCALE)
    # macOS draws the window background itself, so fill it before Qt paints the widgets.
    pm.fill(widget.palette().color(QPalette.ColorRole.Window))
    widget.render(pm)
    pm.save(str(path))
    print(f"Wrote {path.relative_to(ROOT)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", help="Version label to show, such as v1.2.0")
    args = parser.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="pagatica-shots-"))
    os.environ["PAGATICA_DATA_DIR"] = str(tmp / "data")  # No real settings or history load
    sys.path.insert(0, str(ROOT))

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    if sys.platform.startswith("linux"):
        app.setStyle("Fusion")

    from pagatica import update_check
    from pagatica.book import SECTION, Book, Chapter, import_chapter
    from pagatica.profiles import Design
    from pagatica.settings import Settings, SettingsStore
    from pagatica.ui.main_window import MainWindow
    from pagatica.ui.workers import CheckWorker

    label = args.version or newest_tag()
    if label:  # Only inside this script: the source keeps its development version.
        update_check.display_version = lambda version=None: label

    books = tmp / "Books" / "The Harbour Keeper"
    books.mkdir(parents=True)
    draw_cover(books / "cover.jpg")
    for name, text in CHAPTERS.items():
        (books / name).write_text(text, encoding="utf-8")

    def sample() -> Book:
        book = Book(
            title="The Harbour Keeper",
            subtitle="A novel",
            author="Mara Ellison",
            language="en-GB",
            font="literata",
            cover=books / "cover.jpg",
            description="A new keeper arrives at a lighthouse that has been dark for three nights.",
        )
        book.chapters = [import_chapter(books / n) for n in CHAPTERS]
        for at, title in SECTIONS:
            book.chapters.insert(at, Chapter(title, kind=SECTION))
        return book

    OUT.mkdir(parents=True, exist_ok=True)
    for scheme in ("light", "dark"):
        # The window applies View > Appearance when it opens, so set the scheme there.
        window = MainWindow(SettingsStore(None), Settings(appearance=scheme))
        window.resize(*SIZE)
        book = sample()
        window.profiles.save("My novels", Design.of(book))  # In memory only
        window.load_book(book, None)
        window.setWindowModified(False)
        window.show()
        window.select_chapter(window.book.chapters[2].id)  # The lamp room
        window.set_stage("write")
        app.processEvents()
        render(window, OUT / f"write-{scheme}.png")

        window.reader.set_device("phone")
        window.set_stage("design")
        app.processEvents()
        render(window, OUT / f"design-{scheme}.png")
        window.reader.set_device("ereader")

        window.on_check_finished(CheckWorker(window.book).work())  # The check, without a thread
        window.set_stage("check")
        app.processEvents()
        render(window, OUT / f"check-{scheme}.png")

        window.set_stage("publish")
        app.processEvents()
        render(window, OUT / f"publish-{scheme}.png")
        window.setWindowModified(False)
        window.close()
        window.deleteLater()
        app.processEvents()
    return 0


if __name__ == "__main__":
    sys.exit(main())
