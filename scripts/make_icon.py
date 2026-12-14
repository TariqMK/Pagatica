"""Draws Pagatica's app icon (a cloth-bound book) and writes the PNG, ICO and macOS ICNS files.

Run from the repo root: python scripts/make_icon.py. The .icns needs macOS (iconutil).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "pagatica" / "assets"
ICON_DIR = ROOT / "assets" / "icon"


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 1024, size / 1024)

    # Tile on Apple's grid: 824 px body, 100 px margin, ~185 px corner radius.
    tile = QRectF(100, 100, 824, 824)
    tile_path = QPainterPath()
    tile_path.addRoundedRect(tile, 185, 185)
    bg = QLinearGradient(QPointF(0, 100), QPointF(0, 924))
    bg.setColorAt(0, QColor("#f6f2ea"))
    bg.setColorAt(1, QColor("#e9e2d5"))
    p.fillPath(tile_path, bg)

    # Book: cloth cover with spine, page block on the right edge.
    book = QRectF(312, 212, 400, 560)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 38))
    p.drawRoundedRect(book.translated(10, 18), 18, 18)
    pages = QRectF(book.right() - 30, book.top() + 14, 44, book.height() - 28)
    p.setBrush(QColor("#fbf8f1"))
    p.drawRoundedRect(pages, 10, 10)
    p.setPen(QColor("#d9d1c2"))
    for i in range(1, 6):
        x = pages.left() + 14 + i * 4.5
        p.drawLine(QPointF(x, pages.top() + 10), QPointF(x, pages.bottom() - 10))
    p.setPen(Qt.PenStyle.NoPen)

    cover = QPainterPath()
    cover.addRoundedRect(book, 18, 18)
    cloth = QLinearGradient(QPointF(book.left(), 0), QPointF(book.right(), 0))
    cloth.setColorAt(0, QColor("#1d4652"))
    cloth.setColorAt(1, QColor("#245766"))
    p.fillPath(cover, cloth)
    p.save()
    p.setClipPath(cover)
    p.fillRect(QRectF(book.left(), book.top(), 54, book.height()), QColor(0, 0, 0, 70))
    p.fillRect(QRectF(book.left() + 54, book.top(), 4, book.height()), QColor(255, 255, 255, 46))
    p.restore()

    # Title plate: two rules set like type
    gold = QColor("#e4d6b4")
    p.setBrush(gold)
    p.drawRoundedRect(QRectF(book.left() + 120, book.top() + 150, 190, 18), 9, 9)
    p.drawRoundedRect(QRectF(book.left() + 150, book.top() + 196, 130, 14), 7, 7)
    p.drawRoundedRect(QRectF(book.left() + 186, book.top() + 410, 58, 8), 4, 4)
    p.end()
    return img


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    big = draw(1024)
    big.save(str(OUT_DIR / "pagatica.png"))  # Window icon at run time
    big.save(str(ICON_DIR / "pagatica.png"))  # Linux build icon
    draw(256).save(str(ICON_DIR / "pagatica.ico"))
    if shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "pagatica.iconset"
            iconset.mkdir()
            for pts in (16, 32, 128, 256, 512):
                draw(pts).save(str(iconset / f"icon_{pts}x{pts}.png"))
                draw(pts * 2).save(str(iconset / f"icon_{pts}x{pts}@2x.png"))
            subprocess.run(
                ["iconutil", "-c", "icns", str(iconset), "-o", str(ICON_DIR / "pagatica.icns")],
                check=True,
            )
    else:
        print("iconutil not found: pagatica.icns not updated (run this on macOS)")
    print(f"Icons written to {ICON_DIR.relative_to(ROOT)} and {OUT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
