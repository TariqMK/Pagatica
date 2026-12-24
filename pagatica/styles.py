"""Reading style presets: the EPUB's stylesheet and a matching one for the preview."""

from __future__ import annotations

from dataclasses import dataclass

from .fonts import BookFont


@dataclass(frozen=True)
class Style:
    key: str
    name: str
    summary: str
    family: str  # "serif" or "sans-serif"
    size_em: float
    line_height: float
    indent: bool  # Book-style first-line indents instead of a gap between paragraphs


STYLES: dict[str, Style] = {
    s.key: s
    for s in (
        Style("classic", "Classic", "Serif, indented paragraphs", "serif", 1.0, 1.5, True),
        Style("modern", "Modern", "Sans serif, spaced paragraphs", "sans-serif", 1.0, 1.6, False),
        Style("large", "Large print", "Serif, larger type", "serif", 1.25, 1.65, True),
        Style("compact", "Compact", "Serif, tighter lines", "serif", 0.95, 1.35, True),
    )
}

DEFAULT_STYLE = "classic"


def get_style(key: str) -> Style:
    return STYLES.get(key, STYLES[DEFAULT_STYLE])


def _paragraphs(style: Style) -> str:
    if style.indent:
        return (
            "p { margin: 0; text-indent: 1.4em; }\n"
            "h1 + p, h2 + p, h3 + p, hr + p, blockquote + p, p.first, .chapter-title + p "
            "{ text-indent: 0; }\n"
        )
    return "p { margin: 0 0 0.9em 0; text-indent: 0; }\n"


def epub_css(key: str, font: BookFont | None = None) -> str:
    """The stylesheet written into the book. Readers may override fonts; layout stays."""
    s = get_style(key)
    family = f'"{font.name}", {font.generic}' if font else s.family
    return (
        '@charset "utf-8";\n'
        f"body {{ font-family: {family}; font-size: {s.size_em}em; "
        f"line-height: {s.line_height}; margin: 0 5%; }}\n"
        "h1, h2, h3, h4 { line-height: 1.25; font-weight: normal; "
        "page-break-after: avoid; break-after: avoid; }\n"
        "h1 { font-size: 1.6em; margin: 2.5em 0 1.5em 0; text-align: center; }\n"
        "h2 { font-size: 1.3em; margin: 1.8em 0 0.8em 0; }\n"
        "h3 { font-size: 1.1em; margin: 1.5em 0 0.6em 0; }\n"
        + _paragraphs(s)
        + "blockquote { margin: 1em 1.5em; font-style: italic; }\n"
        "hr { border: 0; text-align: center; margin: 1.5em 0; }\n"
        'hr::after { content: "\\2042"; }\n'
        "img { max-width: 100%; height: auto; }\n"
        "figure.picture { margin: 1em auto; padding: 0; page-break-inside: avoid; "
        "break-inside: avoid; }\n"
        "figure.picture img { width: 100%; }\n"
        "figure.left { float: left; margin: 0.3em 1em 0.6em 0; }\n"
        "figure.right { float: right; margin: 0.3em 0 0.6em 1em; }\n"
        "figcaption { font-size: 0.85em; font-style: italic; text-align: center; "
        "text-indent: 0; margin-top: 0.4em; }\n"
        "h1, h2, h3, h4, hr { clear: both; }\n"
        "figure, .image { text-align: center; margin: 1em 0; text-indent: 0; }\n"
        "pre, code { font-family: monospace; font-size: 0.9em; }\n"
        "pre { white-space: pre-wrap; margin: 1em 0; }\n"
        "table { border-collapse: collapse; margin: 1em 0; }\n"
        "th, td { border: 1px solid #999; padding: 0.2em 0.5em; }\n"
        "ul, ol { margin: 0.5em 0 0.9em 1.2em; padding: 0; }\n"
        ".footnote { font-size: 0.85em; }\n"
        "section.centred { text-align: center; margin-top: 25%; }\n"
        "section.centred p { text-indent: 0; margin: 0 0 1em 0; }\n"
        "section.matter h1 { margin-top: 1.5em; }\n"
        "section.cover { text-align: center; margin: 0; padding: 0; }\n"
        "section.cover img { max-height: 100%; }\n"
    )


def preview_css(key: str, body_family: str, base_px: float, line_spacing: float = 1.2) -> str:
    """A stylesheet for Qt's rich text preview, which supports a subset of CSS.

    Qt applies a percentage to the font's own line spacing, not to its size. line_spacing is
    that spacing as a multiple of the size: about 1.2 for system fonts, more for some book fonts.
    """
    s = get_style(key)
    size = base_px * s.size_em
    lh = int(s.line_height / line_spacing * 100)
    p_rule = (
        f"p {{ margin: 0; text-indent: {size * 1.4:.0f}px; line-height: {lh}%; }}"
        if s.indent
        else f"p {{ margin: 0 0 {size * 0.9:.0f}px 0; line-height: {lh}%; }}"
    )
    return (
        f"body {{ font-family: '{body_family}'; font-size: {size:.1f}px; }}\n"
        f"h1 {{ font-size: {size * 1.6:.0f}px; font-weight: normal; text-align: center; "
        f"margin-top: {size * 1.5:.0f}px; margin-bottom: {size * 1.5:.0f}px; }}\n"
        f"h2 {{ font-size: {size * 1.3:.0f}px; font-weight: normal; margin-top: {size:.0f}px; }}\n"
        f"h3 {{ font-size: {size * 1.1:.0f}px; font-weight: normal; }}\n"
        f"{p_rule}\n"
        "p.first { text-indent: 0px; }\n"
        f"p.caption {{ text-indent: 0px; font-style: italic; font-size: {size * 0.85:.0f}px; }}\n"
        "a.missing-image, .missing-image { color: #b3402e; text-decoration: none; }\n"
        f"li {{ line-height: {lh}%; }}\n"
        f"blockquote {{ font-style: italic; margin-left: {size * 1.5:.0f}px; }}\n"
        "pre, code { font-family: monospace; }\n"
        "hr.scene { margin: 12px 0; }\n"
    )
