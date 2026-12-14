"""Builds every Pagatica brand image from assets/icon/*.svg and assets/brand.json.

Writes:
  assets/icon/pagatica.png     1024 x 1024 (Linux build, docs)
  assets/icon/pagatica.ico     16-256 px, PNG-encoded (Windows build)
  assets/icon/pagatica.icns    16-1024 px with @2x sizes (macOS build)
  pagatica/assets/pagatica.png 1024 x 1024 window icon, bundled with the app
  assets/banner.png            README banner, 1280 x 320 at 2x
  assets/social-card.png       GitHub social preview, 1280 x 640
  assets/brand-board.png       brand board, 1600 x 1250 at 2x
  docs/icon.svg, docs/apple-touch-icon.png (180 px), docs/social-card.png   site copies

Run from the repo root with the project's Python (needs PySide6): python assets/make_assets.py
Sizes of 32 px and under use the simplified icon, pagatica-small.svg.
The social card and brand board come from the standard brand kit in assets/brandkit/.
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QPainter,
    QPen,
)
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BRAND = json.loads((HERE / "brand.json").read_text(encoding="utf-8-sig"))
MASTER = HERE / BRAND["icon"]
SMALL = HERE / BRAND["icon_small"]
DARK = BRAND["themes"]["dark"]
# Banner and card use the surface colour, a step above the black icon tile, so its edge shows.
CARD_BG = DARK["surface"]

ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
# ICNS entry types with the pixel size each one holds.
ICNS_TYPES = [
    ("icp4", 16), ("icp5", 32), ("icp6", 64), ("ic07", 128), ("ic08", 256), ("ic09", 512),
    ("ic10", 1024), ("ic11", 32), ("ic12", 64), ("ic13", 256), ("ic14", 512),
]  # fmt: skip
SMALL_TYPES = {"icp4", "icp5", "ic11"}  # 16 px, 32 px and 16@2x: drawn from the small master


def render_svg(path: Path, size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(str(path)).render(p, QRectF(0, 0, size, size))
    p.end()
    return img


def icon(size: int, small: bool | None = None) -> QImage:
    use_small = size <= 32 if small is None else small
    return render_svg(SMALL if use_small else MASTER, size)


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def write_ico(path: Path) -> None:
    images = [png_bytes(icon(s)) for s in ICO_SIZES]
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in zip(ICO_SIZES, images, strict=True):
        dim = 0 if size >= 256 else size
        out += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(out + b"".join(images))


def write_icns(path: Path) -> None:
    body = b""
    for kind, size in ICNS_TYPES:
        data = png_bytes(icon(size, small=kind in SMALL_TYPES))
        body += kind.encode() + struct.pack(">I", 8 + len(data)) + data
    path.write_bytes(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def font(families: list[str], pixels: int, weight: QFont.Weight) -> QFont:
    available = set(QFontDatabase.families())
    f = QFont()
    f.setFamilies([x for x in families if x in available] or families)
    f.setPixelSize(pixels)
    f.setWeight(weight)
    return f


def write_banner(path: Path) -> None:
    """Icon left, name and tagline right, centred as one group on the darkest background."""
    w, h, scale = 1280, 320, 2
    img = QImage(w * scale, h * scale, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.scale(scale, scale)
    p.setPen(QPen(QColor(DARK["border"]), 1))
    p.setBrush(QColor(CARD_BG))
    p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 24, 24)

    name_font = font(BRAND["fonts"]["ui"], 96, QFont.Weight.DemiBold)
    tag_font = font(BRAND["fonts"]["mono"], 24, QFont.Weight.Normal)
    nm, tm = QFontMetricsF(name_font), QFontMetricsF(tag_font)
    icon_size, gap, line_gap = 176, 40, 18
    name_ink = nm.tightBoundingRect(BRAND["name"])
    text_w = max(nm.horizontalAdvance(BRAND["name"]), tm.horizontalAdvance(BRAND["tagline"]))
    text_h = nm.capHeight() + nm.descent() + line_gap + tm.ascent()
    left = (w - (icon_size + gap + text_w)) / 2
    p.drawImage(QRectF(left, (h - icon_size) / 2, icon_size, icon_size), icon(icon_size * scale))

    x = left + icon_size + gap - name_ink.left()
    top = (h - text_h) / 2
    p.setFont(name_font)
    p.setPen(QColor(DARK["text"]))
    p.drawText(x, top + nm.capHeight(), BRAND["name"])
    p.setFont(tag_font)
    p.setPen(QColor(DARK["text_secondary"]))
    p.drawText(x, top + nm.capHeight() + nm.descent() + line_gap + tm.ascent(), BRAND["tagline"])
    p.end()
    img.save(str(path))


def run_kit(args: list[str]) -> None:
    subprocess.run([sys.executable, *args], check=True, cwd=ROOT)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841 - needed for fonts
    icon_dir = MASTER.parent
    icon(1024).save(str(icon_dir / "pagatica.png"))
    icon(1024).save(str(ROOT / "pagatica" / "assets" / "pagatica.png"))
    write_ico(icon_dir / "pagatica.ico")
    write_icns(icon_dir / "pagatica.icns")
    write_banner(HERE / "banner.png")
    print("Wrote the icon files and assets/banner.png")

    fonts = BRAND["fonts"]
    run_kit([
        str(HERE / "brandkit" / "make_social_card.py"),
        "--name", BRAND["name"], "--tagline", BRAND["tagline"],
        "--subline", "Windows · macOS · Linux",
        "--icon", str(MASTER), "--out", str(HERE / "social-card.png"),
        "--bg", CARD_BG, "--title", DARK["text"],
        "--tagline-color", DARK["text_secondary"], "--subline-color", DARK["text_muted"],
        "--title-font", *fonts["ui"], "--tagline-font", *fonts["mono"],
        *sys.argv[1:],  # for example --guides <file> to check the safe area
    ])  # fmt: skip
    run_kit([
        str(HERE / "brandkit" / "make_brand_board.py"), str(HERE / "brand.json"),
        "--out", str(HERE / "brand-board.png"),
    ])  # fmt: skip
    write_site_copies()
    return 0


def write_site_copies() -> None:
    """GitHub Pages serves only docs/, so the site keeps its own copies of the brand files."""
    docs = ROOT / "docs"
    if not docs.is_dir():
        return
    shutil.copyfile(MASTER, docs / "icon.svg")
    shutil.copyfile(HERE / "social-card.png", docs / "social-card.png")
    # Apple touch icons should be opaque: fill the corners with the tile colour.
    touch = QImage(180, 180, QImage.Format.Format_ARGB32_Premultiplied)
    touch.fill(QColor(DARK["bg"]))
    p = QPainter(touch)
    p.drawImage(0, 0, icon(180))
    p.end()
    touch.save(str(docs / "apple-touch-icon.png"))
    print("Wrote the site copies in docs/")


if __name__ == "__main__":
    sys.exit(main())
