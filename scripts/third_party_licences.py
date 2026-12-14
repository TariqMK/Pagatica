"""Writes pagatica/assets/THIRD-PARTY-LICENSES.txt: licence notices for everything a build bundles.

The release workflow runs it before PyInstaller. Run from the repo root.
"""

from __future__ import annotations

import sys
import sysconfig
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "pagatica" / "assets" / "THIRD-PARTY-LICENSES.txt"
RULE = "=" * 78

# Python packages that ship their licence text in their metadata.
PACKAGES = ["Markdown", "truststore"]


def package_section(name: str) -> str:
    dist = metadata.distribution(name)
    texts = [
        f.read_text(encoding="utf-8")
        for f in dist.files or []
        if "licen" in f.name.lower() or "copying" in f.name.lower()
    ]
    if not texts:
        raise SystemExit(f"No licence file found for {name}")
    licence = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
    return f"{name} {dist.version} ({licence})\n\n" + "\n\n".join(t.strip() for t in texts)


def python_section() -> str:
    candidates = [
        Path(sysconfig.get_paths()["stdlib"]) / "LICENSE.txt",
        Path(sys.base_prefix) / "LICENSE.txt",
    ]
    for path in candidates:
        if path.is_file():
            return (
                f"Python {sys.version.split()[0]} (PSF License)\n\n"
                + path.read_text(encoding="utf-8").strip()
            )
    raise SystemExit("Python's LICENSE.txt not found")


def qt_section() -> str:
    pyside = metadata.version("PySide6-Essentials")
    lgpl = (ROOT / "assets" / "licences" / "LGPL-3.0.txt").read_text(encoding="utf-8")
    return (
        f"Qt for Python (PySide6-Essentials and shiboken6 {pyside}) and Qt {pyside}\n"
        "Used under the GNU Lesser General Public License v3. Source code: "
        "https://code.qt.io/cgit/pyside/pyside-setup.git and https://code.qt.io/qt/qt5.git\n"
        "The LGPL v3 adds to the GNU GPL v3, which is in Pagatica's own LICENSE.\n\n" + lgpl.strip()
    )


def fonts_section() -> str:
    """The SIL Open Font License of each bundled book font."""
    folder = ROOT / "pagatica" / "assets" / "fonts"
    parts = []
    for ofl in sorted(folder.glob("*/OFL.txt")):
        parts.append(f"Font: {ofl.parent.name}\n\n" + ofl.read_text(encoding="utf-8-sig").strip())
    if not parts:
        raise SystemExit("No font licences found in pagatica/assets/fonts")
    return "Book fonts (SIL Open Font License 1.1)\n\n" + f"\n\n{'-' * 78}\n\n".join(parts)


def main() -> int:
    lucide = (ROOT / "pagatica" / "assets" / "icons" / "LICENSE.txt").read_text(encoding="utf-8")
    sections = [
        "Pagatica includes the following third-party software.",
        qt_section(),
        *(package_section(p) for p in PACKAGES),
        python_section(),
        "Lucide icons (ISC License)\n\n" + lucide.strip(),
        fonts_section(),
    ]
    OUT.write_text(f"\n\n{RULE}\n\n".join(sections) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
