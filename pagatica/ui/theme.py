"""Colours, fonts and icons for the interface, light or dark as the system or the user chooses."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from functools import cache

from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontInfo,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

from .. import symbols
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


_SYSTEM_DARK: bool | None = None  # The system palette's darkness, read before ours replaces it

APPEARANCES = [("system", "Match System"), ("light", "Light"), ("dark", "Dark")]
_appearance = "system"


def appearance() -> str:
    return _appearance


def set_appearance(mode: str) -> None:
    """Light, dark or the system's choice. Qt is told too, so native parts such as the
    macOS title bar and menus follow. Call install() and restyle afterwards."""
    global _appearance
    _appearance = mode if mode in dict(APPEARANCES) else "system"
    scheme = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}
    QGuiApplication.styleHints().setColorScheme(scheme.get(_appearance, Qt.ColorScheme.Unknown))


def is_dark() -> bool:
    if _appearance != "system":
        return _appearance == "dark"
    hints = QGuiApplication.styleHints()
    if hints.colorScheme() != Qt.ColorScheme.Unknown:
        return hints.colorScheme() == Qt.ColorScheme.Dark
    if _SYSTEM_DARK is not None:
        return _SYSTEM_DARK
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


@cache
def symbol_family() -> str:
    """Loads the symbol font into Qt. Returns its family name."""
    QFontDatabase.addApplicationFont(str(symbols.font_file()))
    return symbols.FONT_NAME


def with_symbols(font: QFont) -> QFont:
    """The font, with the symbol font for the characters it doesn't have."""
    # The real name: Qt would pass over an alias such as "Sans Serif" and use the symbol font
    font.setFamilies([QFontInfo(font).family(), symbol_family()])
    return font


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


@dataclass(frozen=True)
class Colors:
    """One set of colours for the whole window. Neutrals carry no hue; gold is the one accent."""

    bg: str  # Window
    bar: str  # Top bar
    strip: str  # Chapter strip
    card: str  # Cards, fields and the editor
    ink: str  # Primary text
    ink2: str  # Body text in the editor
    muted: str  # Secondary text, at least 4.5 : 1 on bg and card
    hair: str  # Hairlines
    seg: str  # Switch track
    seg_on: str  # Selected switch segment
    button: str  # Main button
    button_text: str
    paper: str  # Preview page and chapter cards
    paper_ink: str
    line: str  # Placeholder lines, empty bar segments
    desk_top: str  # Around the preview, centre of the light
    desk_bottom: str
    bezel: str  # The reader device
    accent: str  # Gold: selection and the one thing that matters
    accent_ink: str  # Gold as text, dark enough to read
    ok: str
    warn: str
    error: str
    warn_bg: str
    error_bg: str


LIGHT = Colors(
    bg="#f3f1ec", bar="#faf9f6", strip="#efece6", card="#ffffff", ink="#1f1d1a",
    ink2="#36332e", muted="#6b675f", hair="#e0dcd3", seg="#e7e3db", seg_on="#ffffff",
    button="#1f1d1a", button_text="#f6ecd5", paper="#fcfbf8", paper_ink="#1f1c18",
    line="#d9d4c9", desk_top="#f9f7f3", desk_bottom="#e5e0d6", bezel="#2a2a2d",
    accent="#c9a96a", accent_ink="#8a6a2c", ok="#4f7f4a", warn="#b7862b", error="#b4483c",
    warn_bg="#fbf4e3", error_bg="#f9e8e5",
)  # fmt: skip
DARK = Colors(
    bg="#0e0e0f", bar="#161618", strip="#131315", card="#1c1c1f", ink="#ecebe8",
    ink2="#cfccc6", muted="#94918b", hair="#2c2c2f", seg="#202023", seg_on="#323237",
    button="#ecebe8", button_text="#141416", paper="#1f1e1c", paper_ink="#e8e4dc",
    line="#3b3934", desk_top="#1e1e21", desk_bottom="#101012", bezel="#2c2c30",
    accent="#c9a96a", accent_ink="#d8ba7e", ok="#82b37d", warn="#d6ab52", error="#e5806f",
    warn_bg="#27210f", error_bg="#2b1714",
)  # fmt: skip


def colors() -> Colors:
    return DARK if is_dark() else LIGHT


def qc(name: str, alpha: float = 1.0) -> QColor:
    c = QColor(name)
    c.setAlphaF(alpha)
    return c


def mix(a: QColor | str, b: QColor | str, t: float) -> QColor:
    """A colour t of the way from a to b."""
    a, b = QColor(a), QColor(b)
    return QColor(
        round(a.red() + (b.red() - a.red()) * t),
        round(a.green() + (b.green() - a.green()) * t),
        round(a.blue() + (b.blue() - a.blue()) * t),
    )


def text_color() -> QColor:
    return QColor(colors().ink)


def secondary_text() -> QColor:
    return QColor(colors().muted)


def markup_color() -> QColor:
    """Markdown symbols in the editor: present but quieter than the words."""
    c = colors()
    return mix(c.card, c.ink, 0.4)


def hairline() -> QColor:
    return QColor(colors().hair)


def desk_color() -> QColor:
    return QColor(colors().desk_bottom)


def paper_colors() -> tuple[QColor, QColor]:
    """Page and ink for the preview: warm paper by day, a night page in dark mode."""
    c = colors()
    return QColor(c.paper), QColor(c.paper_ink)


def css(color: QColor | str) -> str:
    color = QColor(color)
    if color.alpha() == 255:
        return color.name()
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alphaF():.2f})"


def app_palette() -> QPalette:
    """Qt's palette from our colours, so menus, fields and dialogs match the window."""
    c = colors()
    pal = QPalette()
    R = QPalette.ColorRole
    roles = {
        R.Window: c.bg, R.WindowText: c.ink, R.Base: c.card, R.AlternateBase: c.strip,
        R.Text: c.ink, R.Button: c.card, R.ButtonText: c.ink, R.BrightText: c.ink,
        R.ToolTipBase: c.card, R.ToolTipText: c.ink, R.PlaceholderText: c.muted,
        R.Link: c.accent_ink, R.LinkVisited: c.accent_ink, R.HighlightedText: c.ink,
        R.Light: c.card, R.Midlight: c.hair, R.Mid: c.hair, R.Dark: c.line, R.Shadow: "#000000",
    }  # fmt: skip
    for r, value in roles.items():
        pal.setColor(r, QColor(value))
    pal.setColor(R.Highlight, mix(c.card, c.accent, 0.42))
    pal.setColor(R.Accent, QColor(c.accent))
    disabled = mix(c.bg, c.ink, 0.38)
    for r in (R.Text, R.ButtonText, R.WindowText):
        pal.setColor(QPalette.ColorGroup.Disabled, r, disabled)
    return pal


def install(app: QApplication) -> None:
    """One look on every system: Fusion, drawn in our colours. Call again when the mode changes."""
    global _SYSTEM_DARK
    if _SYSTEM_DARK is None:
        _SYSTEM_DARK = app.palette().color(QPalette.ColorRole.Window).lightness() < 128
    if app.style().name().lower() != "fusion":
        app.setStyle("Fusion")
    app.setPalette(app_palette())
    symbol_family()  # The preview names it in its stylesheet


# ---- Icons ------------------------------------------------------------------------------------


@cache
def _svg(name: str) -> bytes:
    return asset("icons", f"{name}.svg").read_bytes()


def icon(name: str, color: QColor | str | None = None, size: int = 18) -> QIcon:
    """A Lucide icon drawn in the text colour with a 1.5 stroke, at every common display scale.

    Windows often runs at 125 % or 150 %. With only 1x and 2x, Qt shrinks the 2x picture there,
    which blurs the thin strokes.
    """
    color = QColor(color) if color else secondary_text()
    data = (
        _svg(name)
        .replace(b"currentColor", color.name().encode())
        .replace(b'stroke-width="2"', b'stroke-width="1.5"')
    )
    renderer = QSvgRenderer(QByteArray(data))
    result = QIcon()
    for scale in (1, 1.25, 1.5, 1.75, 2, 2.5, 3):
        px = round(size * scale)
        pm = QPixmap(px, px)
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
