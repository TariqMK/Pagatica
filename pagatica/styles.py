"""Reading style presets and the layout choices on top of them: the EPUB's stylesheet and a
matching one for the preview."""

from __future__ import annotations

from dataclasses import dataclass

from .fonts import BookFont
from .formatting import SIDES
from .symbols import FONT_NAME


@dataclass(frozen=True)
class Style:
    key: str
    name: str
    summary: str
    family: str  # "serif" or "sans-serif"
    size_em: float
    line_height: float
    line: str  # The line spacing step nearest to line_height
    indent: bool  # Book-style first-line indents instead of a gap between paragraphs

    def steps(self) -> dict[str, str]:
        """The step this style uses for every layout choice."""
        return {
            "gap": "none" if self.indent else "medium",
            "indent": "medium" if self.indent else "none",
            "line": self.line,
            "align": "default",
            "hyphens": "default",
            "margins": "normal",
            "heading_size": "medium",
            "heading_align": "centre",
            "heading_space": "medium",
            "scene": "asterisks",
        }


STYLES: dict[str, Style] = {
    s.key: s
    for s in (
        Style(
            "classic", "Classic", "Serif, indented paragraphs", "serif", 1.0, 1.5, "normal", True,
        ),
        Style(
            "modern", "Modern", "Sans serif, spaced paragraphs",
            "sans-serif", 1.0, 1.6, "relaxed", False,
        ),
        Style("large", "Large print", "Serif, larger type", "serif", 1.25, 1.65, "relaxed", True),
        Style("compact", "Compact", "Serif, tighter lines", "serif", 0.95, 1.35, "tight", True),
    )
}  # fmt: skip

DEFAULT_STYLE = "classic"


def get_style(key: str) -> Style:
    return STYLES.get(key, STYLES[DEFAULT_STYLE])


# Scene breaks, as rules for <hr>. Lines and shapes are borders, not backgrounds or pictures, so
# they take the colour of the text, also in a reading app's night mode.
_BREAK = "hr { border: 0; color: inherit; text-align: center; margin: 1.5em auto; "
_SIDE_LINES = (  # One thin box whose wide left and right borders are the two lines
    "overflow: visible; padding: 0.3em 0; }\n"
    'hr::before { content: ""; display: block; width: 1.4em; height: 1px; margin: 0 auto; '
    "border: 0 solid; border-width: 0 2.5em; }\n"
)
# In Design they fill rows of three. The longest names share a column, so they fit a small window.
SCENE_BREAKS: dict[str, tuple[str, str]] = {
    "asterisks": (
        "Asterisks",
        "hr { border: 0; text-align: center; margin: 1.5em 0; }\n"
        'hr::after { content: "\\2042"; }\n',
    ),
    "dots": ("Dots", _BREAK + '}\nhr::after { content: "\\2022\\2003\\2022\\2003\\2022"; }\n'),
    "diamonds": (  # The outer two are shadows. Turned by 45 degrees, they land side by side
        "Three diamonds",
        _BREAK + "overflow: visible; padding: 0.3em 0; }\n"
        'hr::after { content: ""; display: block; width: 0; height: 0; margin: 0 auto; '
        "border: 0.17em solid; box-shadow: 0.85em -0.85em, -0.85em 0.85em; "
        "-webkit-transform: rotate(45deg); transform: rotate(45deg); }\n",
    ),
    "line": ("Short line", _BREAK + "border-top: 1px solid; width: 4em; }\n"),
    "diamond": (
        "Diamond",
        _BREAK + _SIDE_LINES + 'hr::after { content: ""; display: block; width: 0; height: 0; '
        "margin: -0.23em auto 0 auto; border: 0.2em solid; "
        "-webkit-transform: rotate(45deg); transform: rotate(45deg); }\n",
    ),
    "dotted": (
        "Dotted centre",
        _BREAK
        + _SIDE_LINES.replace("1.4em", "2.2em")
        + 'hr::after { content: ""; display: block; width: 0; height: 0; '
        "margin: -0.13em auto 0 auto; border: 0.1em solid; border-radius: 50%; "
        "box-shadow: 0.5em 0, -0.5em 0; }\n",
    ),
    "circle": (
        "Open circle",
        _BREAK + _SIDE_LINES + 'hr::after { content: ""; display: block; width: 0.4em; '
        "height: 0.4em; margin: -0.29em auto 0 auto; border: 1px solid; border-radius: 50%; }\n",
    ),
}
# The scene breaks the preview shows as text. It draws the others. Qt collapses wider spaces.
SCENE_TEXT = {"asterisks": "⁂", "dots": "•\u00a0\u00a0•\u00a0\u00a0•"}

# Every layout choice: its steps, each with a label and a value. A book stores only the steps that
# differ from its reading style, as {choice: step}.
_AMOUNTS = ("none", "None"), ("small", "Small"), ("medium", "Medium"), ("large", "Large")


def _amounts(*values: float) -> dict[str, tuple[str, float]]:
    return {k: (label, v) for (k, label), v in zip(_AMOUNTS[-len(values) :], values, strict=True)}


LAYOUT: dict[str, dict[str, tuple[str, object]]] = {
    "gap": _amounts(0, 0.5, 0.9, 1.5),  # em, after a paragraph
    "indent": _amounts(0, 0.8, 1.4, 2.2),  # em
    "line": {
        "tight": ("Tight", 1.35),
        "normal": ("Normal", 1.5),
        "relaxed": ("Relaxed", 1.65),
        "loose": ("Loose", 1.9),
    },
    "align": {
        "default": ("Reader's default", ""),
        "left": ("Left", "left"),
        "justify": ("Justified", "justify"),
    },
    "hyphens": {
        "default": ("Reader's default", ""),
        "on": ("On", "auto"),
        "off": ("Off", "manual"),
    },
    "margins": {  # Percent of the screen, on each side
        "none": ("None", 0),
        "narrow": ("Narrow", 2.5),
        "normal": ("Normal", 5),
        "wide": ("Wide", 10),
    },
    "heading_size": _amounts(1.3, 1.6, 2),  # em
    "heading_align": {"left": ("Left", "left"), "centre": ("Centred", "center")},
    "heading_space": _amounts(0.5, 1, 1.6),  # Times the usual space above and below
    "scene": SCENE_BREAKS,
}
# Space beside the text in the preview, as a multiple of the margin each device is drawn with.
PREVIEW_MARGINS = {"none": 0.4, "narrow": 0.7, "normal": 1.0, "wide": 1.6}


def layout_steps(key: str, layout: dict[str, str]) -> dict[str, str]:
    """The step in use for every layout choice: the book's own, or the reading style's."""
    return get_style(key).steps() | clean_layout(layout)


def clean_layout(layout: object) -> dict[str, str]:
    """Only the choices and steps this version knows, so a project file can hold others."""
    if not isinstance(layout, dict):
        return {}
    return {
        k: v for k, v in layout.items() if k in LAYOUT and isinstance(v, str) and v in LAYOUT[k]
    }


def _values(s: Style, layout: dict[str, str] | None, rtl: bool) -> dict[str, object]:
    steps = layout_steps(s.key, layout or {})
    values = {k: LAYOUT[k][step][1] for k, step in steps.items()}
    if steps["line"] == s.line:
        values["line"] = s.line_height  # The style's exact value, not its nearest step
    if rtl:
        for k in ("align", "heading_align"):  # "Left" is the side where lines start
            values[k] = "right" if values[k] == "left" else values[k]
    return values


def _em(value: float) -> str:
    return f"{value:g}em" if value else "0"


def _paragraphs(v: dict) -> str:
    margin = f"0 0 {_em(v['gap'])} 0" if v["gap"] else "0"
    css = f"p {{ margin: {margin}; text-indent: {_em(v['indent'])}; }}\n"
    if v["indent"]:
        css += (
            "h1 + p, h2 + p, h3 + p, hr + p, blockquote + p, p.first, .chapter-title + p "
            "{ text-indent: 0; }\n"
        )
    if v["align"]:
        css += f"p, li {{ text-align: {v['align']}; }}\n"
    if v["hyphens"]:
        h = v["hyphens"]
        css += f"p, li {{ -epub-hyphens: {h}; -webkit-hyphens: {h}; hyphens: {h}; }}\n"
        if h == "auto":
            css += "h1, h2, h3, h4 { -epub-hyphens: manual; -webkit-hyphens: manual; "
            css += "hyphens: manual; }\n"
    return css


def _aligned(inside: str = "") -> str:
    """Rules for the paragraphs, headings and list items that have their own alignment."""
    return "".join(
        ", ".join(f"{x}.align-{side}" for x in ("", *([inside] if inside else [])))
        + f" {{ text-align: {side};{'' if side == 'left' else ' text-indent: 0;'} }}\n"
        for side in SIDES
    )


def epub_css(
    key: str,
    font: BookFont | None = None,
    layout: dict[str, str] | None = None,
    rtl: bool = False,
    symbols: bool = False,
) -> str:
    """The stylesheet written into the book. Readers may override fonts; layout stays."""
    s = get_style(key)
    v = _values(s, layout, rtl)
    start = "right" if rtl else "left"
    space = v["heading_space"]
    # Title pages and the like stay centred whatever the chapters do.
    centred = "section.centred h1, " if v["heading_align"] != "center" else ""
    centred += "section.centred p, section.centred li" if v["align"] else ""
    centred = centred.removesuffix(", ")
    # The symbol font comes after the letters' own font, so it only fills that font's gaps.
    extra = f', "{FONT_NAME}"' if symbols else ""
    family = f'"{font.name}"{extra}, {font.generic}' if font else s.family + extra
    return (
        '@charset "utf-8";\n'
        f"body {{ font-family: {family}; font-size: {s.size_em}em; "
        f"line-height: {v['line']}; margin: 0 {v['margins']:g}{'%' if v['margins'] else ''}; }}\n"
        "h1, h2, h3, h4 { line-height: 1.25; font-weight: normal; "
        "page-break-after: avoid; break-after: avoid; }\n"
        f"h1 {{ font-size: {_em(v['heading_size'])}; "
        f"margin: {_em(2.5 * space)} 0 {_em(1.5 * space)} 0; text-align: {v['heading_align']}; }}\n"
        "h2 { font-size: 1.3em; margin: 1.8em 0 0.8em 0; }\n"
        "h3 { font-size: 1.1em; margin: 1.5em 0 0.6em 0; }\n"
        + _paragraphs(v)
        + "blockquote { margin: 1em 1.5em; font-style: italic; }\n"
        + v["scene"]
        + "img { max-width: 100%; height: auto; }\n"
        "figure.picture { margin: 1em auto; padding: 0; page-break-inside: avoid; "
        "break-inside: avoid; }\n"
        "figure.picture img { width: 100%; }\n"
        "figure.left { float: left; margin: 0.3em 1em 0.6em 0; }\n"
        "figure.right { float: right; margin: 0.3em 0 0.6em 1em; }\n"
        "figcaption { font-size: 0.85em; font-style: italic; text-align: center; "
        "text-indent: 0; margin-top: 0.4em; }\n"
        "h1, h2, h3, h4, hr { clear: both; }\n"
        "figure, .image { text-align: center; margin: 1em 0; text-indent: 0; }\n"
        f"pre, code {{ font-family: monospace{extra}; font-size: 0.9em; }}\n"
        "pre { white-space: pre-wrap; margin: 1em 0; }\n"
        "table { border-collapse: collapse; margin: 1em 0; }\n"
        "th, td { border: 1px solid #999; padding: 0.2em 0.5em; }\n"
        "ul, ol { margin: 0.5em 0 0.9em 1.2em; padding: 0; }\n"
        "section.notes { clear: both; font-size: 0.85em; margin-top: 2.5em; "
        "padding-top: 0.8em; border-top: 1px solid #999; }\n"
        "section.notes p { margin: 0 0 0.4em 0; text-indent: 0; }\n"
        # The number hangs beside the note, so a second paragraph doesn't look like a new note
        f"div.note {{ padding-{start}: 1.8em; }}\n"
        f"span.note-number {{ display: inline-block; min-width: 1.8em; margin-{start}: -1.8em; }}\n"
        "a.footnote-ref, a.footnote-backref { text-decoration: none; }\n"
        "section.centred { text-align: center; margin-top: 25%; }\n"
        "section.centred p { text-indent: 0; margin: 0 0 1em 0; }\n"
        + (f"{centred} {{ text-align: center; }}\n" if centred else "")
        + _aligned("section.centred ")
        + f"section.matter h1 {{ margin-top: {_em(1.5 * space)}; }}\n"
        # The picture's 100% only counts when everything around it has a height too. Without one
        # a cover taller than the screen runs on to a second, almost empty page.
        "html.cover, html.cover body, section.cover { height: 100%; }\n"
        "html.cover body { margin-top: 0; margin-bottom: 0; }\n"
        "section.cover { text-align: center; margin: 0; padding: 0; }\n"
        "section.cover img { display: block; margin: 0 auto; width: auto; height: auto; "
        "max-width: 100%; max-height: 100%; }\n"
    )


# Added to the stylesheet of a book with a Contents page.
CONTENTS_CSS = (
    "ul.contents { list-style: none; margin: 0; padding: 0; }\n"
    "ul.contents li { margin: 0 0 0.6em 0; text-indent: 0; }\n"
    "ul.contents a { color: inherit; text-decoration: none; }\n"
)


def section_css(rtl: bool = False) -> str:
    """Added to the stylesheet of a book with sections."""
    side = "0.6em 1.5em 0 0" if rtl else "0.6em 0 0 1.5em"
    return (
        "section.part h1 { text-align: center; margin-top: 30%; }\n"
        f"ul.contents ul {{ list-style: none; margin: {side}; padding: 0; }}\n"
    )


def preview_heading_px(key: str, base_px: float, layout: dict[str, str] | None = None) -> int:
    """The chapter heading's size in the preview. Qt draws <h1> at its own size whatever the
    stylesheet says, so the page sets this one itself."""
    s = get_style(key)
    return round(base_px * s.size_em * _values(s, layout, False)["heading_size"])


def preview_css(
    key: str,
    body_family: str,
    base_px: float,
    line_spacing: float = 1.2,
    layout: dict[str, str] | None = None,
    rtl: bool = False,
) -> str:
    """A stylesheet for Qt's rich text preview, which supports a subset of CSS.

    Qt applies a percentage to the font's own line spacing, not to its size. line_spacing is
    that spacing as a multiple of the size: about 1.2 for system fonts, more for some book fonts.
    Qt can't hyphenate, and takes justified text and the <h1> size from PageView.set_type instead.
    """
    s = get_style(key)
    v = _values(s, layout, rtl)
    start = "right" if rtl else "left"
    size = base_px * s.size_em
    lh = int(v["line"] / line_spacing * 100)
    align = f" text-align: {v['align']};" if v["align"] else ""
    space = size * 1.5 * v["heading_space"]
    p_rule = (
        f"p {{ margin: 0 0 {size * v['gap']:.0f}px 0; text-indent: {size * v['indent']:.0f}px; "
        f"line-height: {lh}%;{align} }}"
    )
    return (
        f"body {{ font-family: '{body_family}', '{FONT_NAME}'; font-size: {size:.1f}px; }}\n"
        f"h1 {{ font-size: {size * v['heading_size']:.0f}px; font-weight: normal; "
        f"text-align: {v['heading_align']}; "
        f"margin-top: {space:.0f}px; margin-bottom: {space:.0f}px; }}\n"
        f"h2 {{ font-size: {size * 1.3:.0f}px; font-weight: normal; margin-top: {size:.0f}px; }}\n"
        f"h3 {{ font-size: {size * 1.1:.0f}px; font-weight: normal; }}\n"
        f"{p_rule}\n"
        f"{_aligned()}"
        "p.first { text-indent: 0px; }\n"
        f"p.contents {{ text-indent: 0px; margin-bottom: {size * 0.6:.0f}px; }}\n"
        f"p.inside {{ margin-{start}: {size * 1.5:.0f}px; }}\n"
        f"div.note {{ margin-{start}: {size * 0.85:.0f}px; }}\n"
        "div.note p { text-indent: 0px; }\n"
        f"div.note p.first {{ text-indent: {-size * 0.85:.0f}px; }}\n"
        "p.contents a { text-decoration: none; }\n"
        f"p.caption {{ text-indent: 0px; font-style: italic; font-size: {size * 0.85:.0f}px; }}\n"
        "a.missing-image, .missing-image { color: #b3402e; text-decoration: none; }\n"
        f"li {{ line-height: {lh}%;{align} }}\n"
        f"blockquote {{ font-style: italic; margin-left: {size * 1.5:.0f}px; }}\n"
        "pre, code { font-family: monospace; }\n"
        f"p.scene {{ text-indent: 0px; line-height: 100%; "
        f"margin-top: {size * 1.5:.0f}px; margin-bottom: {size * 1.5:.0f}px; }}\n"
    )
