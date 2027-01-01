"""Builds pagatica/assets/fonts/symbols/Regular.ttf: every symbol in pagatica/symbols.py.

The shapes come from four Noto fonts (SIL Open Font License, no Reserved Font Name). For each
symbol the first font in SOURCES that has it is used. Downloads the fonts, or reads them from a
folder given as an argument.

Run from the repo root: uv run --no-project --with fonttools python assets/make_symbol_font.py
"""

from __future__ import annotations

import sys
import tempfile
import urllib.request
from pathlib import Path

from fontTools.merge import Merger
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pagatica.symbols import FONT_NAME, SYMBOLS, font_file  # noqa: E402

SOURCES = ["NotoSerif", "NotoSansSymbols2", "NotoSansSymbols", "NotoSansMath"]
URL = (
    "https://raw.githubusercontent.com/notofonts/notofonts.github.io/main/fonts/"
    "{0}/hinted/ttf/{0}-Regular.ttf"
)


def part(source: Path, symbols: set[str]) -> TTFont:
    """The font with these symbols only, without hints and layout features."""
    font = TTFont(source)
    options = Options()
    options.hinting = False
    options.layout_features = []
    options.notdef_outline = True
    options.drop_tables += ["GDEF", "GPOS", "GSUB", "MATH", "STAT", "meta", "vhea", "vmtx"]
    subsetter = Subsetter(options)
    subsetter.populate(unicodes=[ord(s) for s in symbols])
    subsetter.subset(font)
    return font


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tmp)
        left = set(SYMBOLS)
        parts = []
        for name in SOURCES:
            source = folder / f"{name}-Regular.ttf"
            if not source.is_file():
                urllib.request.urlretrieve(URL.format(name), source)
            has = TTFont(source).getBestCmap()
            mine = {s for s in left if ord(s) in has}
            left -= mine
            if mine:
                parts.append(Path(tmp) / f"part-{name}.ttf")
                part(source, mine).save(parts[-1])
        if left:
            raise SystemExit(f"No source font has: {' '.join(sorted(left))}")
        font = Merger().merge([str(p) for p in parts])

    names = font["name"]
    names.names = []
    for name_id, text in {
        0: "Copyright 2022 The Noto Project Authors (https://github.com/notofonts)",
        1: FONT_NAME,
        2: "Regular",
        3: f"{FONT_NAME} Regular",
        4: f"{FONT_NAME} Regular",
        5: "Version 1.000",
        6: f"{FONT_NAME.replace(' ', '')}-Regular",
        13: "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
        14: "https://scripts.sil.org/OFL",
    }.items():
        names.setName(text, name_id, 3, 1, 0x409)
    # Ordinary line metrics, so a symbol doesn't push the lines around it apart
    font["hhea"].ascent = font["OS/2"].sTypoAscender = font["OS/2"].usWinAscent = 950
    font["hhea"].descent = font["OS/2"].sTypoDescender = -250
    font["OS/2"].usWinDescent = 250
    font["hhea"].lineGap = font["OS/2"].sTypoLineGap = 0
    out = font_file()
    out.parent.mkdir(parents=True, exist_ok=True)
    font.save(out)
    print(f"{out.relative_to(ROOT)}: {len(SYMBOLS)} symbols, {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
