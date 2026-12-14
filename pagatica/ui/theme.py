"""Colours, fonts and icons for the interface. All of it follows the system's light or dark mode."""

from __future__ import annotations

import sys
from functools import cache

from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

from ..fonts import VARIANTS, get_font
from ..paths import asset

SERIF_FAMILIES = [
    "Iowan Old Style", "Charter", "Georgia", "Palatino", "Book Antiqua", "Cambria",
    "Noto Serif", "DejaVu Serif", "Liberation Serif", "Times New Roman",
]  # fmt: skip
SANS_FAMILIES = [
    "Avenir Next", "Helvetica Neue", "Segoe UI", "Noto Sans", "Cantarell", "DejaVu Sans",
    "Liberation Sans", "Arial",
]  # fmt: skip
MONO_FAMILIES = ["SF Mono", "Menlo", "Cascadia Mono", "Consolas", "DejaVu Sans Mono"]


def is_dark() -> bool:
    hints = QGuiApplication.styleHints()
    if hints.colorScheme() != Qt.ColorScheme.Unknown:
        return hints.colorScheme() == Qt.ColorScheme.Dark
    return QApplication.palette().color(QPalette.ColorRole.Window).lightness() < 128


def first_family(candidates: list[str], generic: str) -> str:
    available = set(QFontDatabase.families())
    for name in candidates:
        if name in available:
            return name
    return generic


def serif_family() -> str:
    return first_family(SERIF_FAMILIES, "serif")


def sans_family() -> str:
    return first_family(SANS_FAMILIES, "sans-serif")


@cache
def book_font_family(key: str) -> str | None:
    """Loads a bundled book font into Qt for the preview. Returns its family name."""
    font = get_font(key)
    if not font:
        return None
    family = None
    for variant in VARIANTS:
        try:
            font_id = QFontDatabase.addApplicationFont(str(font.file(variant)))
        except FileNotFoundError:
            continue
        names = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        if variant == "Regular" and names:
            family = names[0]
    return family


def line_spacing(family: str) -> float:
    """The family's own line spacing as a multiple of its size."""
    font = QFont(family)
    font.setPixelSize(100)
    return QFontMetricsF(font).lineSpacing() / 100


def mono_font(point_size: float | None = None) -> QFont:
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    family = first_family(MONO_FAMILIES, font.family())
    font.setFamily(family)
    if point_size:
        font.setPointSizeF(point_size)
    return font


def ui_font(delta: float = 0, weight: QFont.Weight | None = None) -> QFont:
    font = QApplication.font()
    font.setPointSizeF(font.pointSizeF() + delta)
    if weight is not None:
        font.setWeight(weight)
    return font


# ---- Colours ----------------------------------------------------------------------------------


def role(name: QPalette.ColorRole, group=QPalette.ColorGroup.Active) -> QColor:
    return QApplication.palette().color(group, name)


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """A colour t of the way from a to b."""
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


def text_color() -> QColor:
    return role(QPalette.ColorRole.WindowText)


def secondary_text() -> QColor:
    # 68% of the way from background to text keeps above 4.5 : 1 in light and dark mode.
    return mix(role(QPalette.ColorRole.Window), text_color(), 0.68)


def markup_color() -> QColor:
    """Markdown symbols in the editor: present but quieter than the words."""
    return mix(role(QPalette.ColorRole.Base), role(QPalette.ColorRole.Text), 0.45)


def hairline() -> QColor:
    c = QColor(text_color())
    c.setAlphaF(0.12)
    return c


def desk_color() -> QColor:
    """Background around the preview page."""
    window = role(QPalette.ColorRole.Window)
    return window.darker(106) if not is_dark() else window.darker(125)


def paper_colors() -> tuple[QColor, QColor]:
    """Page and ink for the preview: warm paper by day, a night page in dark mode."""
    if is_dark():
        return QColor("#1f1e1d"), QColor("#e8e4dc")
    return QColor("#fcfbf8"), QColor("#1f1c18")


def css(color: QColor) -> str:
    if color.alpha() == 255:
        return color.name()
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alphaF():.2f})"


# ---- Icons ------------------------------------------------------------------------------------


@cache
def _svg(name: str) -> bytes:
    return asset("icons", f"{name}.svg").read_bytes()


def icon(name: str, color: QColor | None = None, size: int = 18) -> QIcon:
    """A Lucide icon drawn in the text colour, at 1x and 2x, with a 1.5 stroke."""
    color = color or secondary_text()
    data = (
        _svg(name)
        .replace(b"currentColor", color.name().encode())
        .replace(b'stroke-width="2"', b'stroke-width="1.5"')
    )
    renderer = QSvgRenderer(QByteArray(data))
    result = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.GlobalColor.transparent)
        pm.setDevicePixelRatio(scale)
        p = QPainter(pm)
        renderer.render(p, QRectF(0, 0, size, size))
        p.end()
        result.addPixmap(pm)
    return result


def app_icon() -> QIcon:
    path = asset("pagatica.png")
    return QIcon(str(path)) if path.exists() else QIcon()


# ---- Windows title bar ------------------------------------------------------------------------


def set_windows_title_bar(widget: QWidget) -> None:
    """Qt colours the Windows title bar from the Windows setting, not the app's theme. Fix it."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        value = ctypes.c_int(1 if is_dark() else 0)
        hwnd = int(widget.winId())
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE, and its pre-20H1 number
            if (
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                )
                == 0
            ):
                break
    except (AttributeError, OSError):
        pass


class TitleBarFilter(QObject):
    """Applies the title bar colour to every window and dialog when it is shown."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QWidget) and obj.isWindow():
            set_windows_title_bar(obj)
        return False
