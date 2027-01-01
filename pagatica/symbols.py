"""The symbols that Pagatica offers, and the small font that goes into a book that uses them.

assets/fonts/symbols/Regular.ttf has every symbol below. After a change to the list, run
assets/make_symbol_font.py to make it again.
"""

from __future__ import annotations

import html
from pathlib import Path

from .paths import asset

FONT_NAME = "Pagatica Symbols"

# Each symbol, a space and its name. Twelve make one row in the panel.
# None of them is an emoji unless a reading app is told so: they are drawn in the text's colour.
_LIST = {
    "Punctuation": """
        — Em dash | – En dash | … Ellipsis | “ Opening double quote | ” Closing double quote
        ‘ Opening single quote | ’ Closing single quote or apostrophe | „ Low double quote
        ‚ Low single quote | « Opening guillemet | » Closing guillemet | ‹ Opening single guillemet
        › Closing single guillemet | ¡ Inverted exclamation mark | ¿ Inverted question mark
        • Bullet | ◦ Hollow bullet | ‣ Triangular bullet | · Middle dot | ‽ Interrobang
        ⁂ Asterism | ※ Reference mark | ‖ Double vertical line | ¦ Broken bar
    """,
    "Signs": """
        © Copyright | ® Registered | ™ Trade mark | ℠ Service mark | ℗ Sound recording copyright
        § Section | ¶ Paragraph | † Dagger | ‡ Double dagger | № Number | ℅ Care of | ° Degree
        ℃ Degrees Celsius | ℉ Degrees Fahrenheit | ′ Prime, feet or minutes
        ″ Double prime, inches or seconds | ‴ Triple prime | ª Feminine ordinal
        º Masculine ordinal | ‰ Per thousand | ‱ Per ten thousand | µ Micro | ℞ Prescription
        ℮ Estimated
    """,
    "Money": """
        £ Pound | € Euro | $ Dollar | ¢ Cent | ¥ Yen or yuan | ₹ Indian rupee | ₨ Rupee
        ₽ Rouble | ₩ Won | ₪ Shekel | ₺ Lira | ₿ Bitcoin
    """,
    "Fractions and small numbers": """
        ½ One half | ⅓ One third | ⅔ Two thirds | ¼ One quarter | ¾ Three quarters | ⅕ One fifth
        ⅖ Two fifths | ⅗ Three fifths | ⅘ Four fifths | ⅙ One sixth | ⅚ Five sixths | ⅛ One eighth
        ⅜ Three eighths | ⅝ Five eighths | ⅞ Seven eighths | ⁰ Superscript 0 | ¹ Superscript 1
        ² Superscript 2, squared | ³ Superscript 3, cubed | ⁴ Superscript 4 | ⁿ Superscript n
        ₁ Subscript 1 | ₂ Subscript 2 | ₃ Subscript 3
    """,
    "Maths": """
        × Multiply | ÷ Divide | ± Plus or minus | − Minus | ≈ About equal | ≠ Not equal
        ≤ Less than or equal | ≥ Greater than or equal | ≡ Identical | √ Square root | ∞ Infinity
        ∝ Proportional to | ∑ Sum | ∏ Product | ∫ Integral | ∂ Partial derivative | ∆ Increment
        ∇ Nabla | ∈ Element of | ∉ Not an element of | ∩ Intersection | ∪ Union | ⊂ Subset of
        ∴ Therefore
    """,
    "Greek letters": """
        α Alpha | β Beta | γ Gamma | δ Delta | ε Epsilon | ζ Zeta | η Eta | θ Theta | ι Iota
        κ Kappa | λ Lambda | μ Mu | ν Nu | ξ Xi | ο Omicron | π Pi | ρ Rho | σ Sigma | ς Final sigma
        τ Tau | υ Upsilon | φ Phi | χ Chi | ψ Psi | ω Omega | Γ Capital gamma | Δ Capital delta
        Θ Capital theta | Λ Capital lambda | Ξ Capital xi | Π Capital pi | Σ Capital sigma
        Υ Capital upsilon | Φ Capital phi | Ψ Capital psi | Ω Capital omega
    """,
    "Arrows": """
        ← Left arrow | → Right arrow | ↑ Up arrow | ↓ Down arrow | ↔ Left and right arrow
        ↕ Up and down arrow | ↖ Up-left arrow | ↗ Up-right arrow | ↘ Down-right arrow
        ↙ Down-left arrow | ↩ Return arrow | ↪ Forward arrow | ⇐ Double left arrow
        ⇒ Double right arrow | ⇑ Double up arrow | ⇓ Double down arrow
        ⇔ Double left and right arrow | ➔ Wide-headed arrow | ➜ Round-tipped arrow
        ➤ Arrowhead | ↳ Down then right arrow | ↵ Enter arrow | ↺ Anticlockwise arrow
        ↻ Clockwise arrow
    """,
    "Ticks, stars and shapes": """
        ✓ Tick | ✔ Heavy tick | ✗ Cross | ✘ Heavy cross | ☐ Empty box | ☑ Ticked box
        ☒ Crossed box | ★ Star | ☆ Outlined star | ✦ Four-pointed star
        ✧ Outlined four-pointed star | ✶ Six-pointed star | ■ Square | □ Outlined square
        ▪ Small square | ▫ Small outlined square | ● Circle | ○ Outlined circle | ◆ Diamond
        ◇ Outlined diamond | ▲ Up triangle | △ Outlined up triangle | ▼ Down triangle
        ▽ Outlined down triangle | ▶ Right triangle | ▷ Outlined right triangle | ◀ Left triangle
        ◁ Outlined left triangle | ◉ Fisheye | ◎ Bullseye | ◊ Lozenge | ✱ Heavy asterisk
        ✳ Eight-spoked asterisk | ✴ Eight-pointed star | ✻ Teardrop asterisk
        ✽ Heavy teardrop asterisk
    """,
    "Ornaments": """
        ❦ Floral heart | ❧ Turned floral heart | ☙ Reversed floral heart | ❀ Outlined flower
        ✿ Flower | ❁ Petalled flower | ✾ Six-petalled flower | ❖ Four diamonds | ❈ Sparkle
        ❉ Balloon asterisk | ❋ Propeller asterisk | ❂ Circled star
    """,
    "Cards, music and weather": """
        ♥ Heart | ♡ Outlined heart | ♠ Spade | ♤ Outlined spade | ♣ Club | ♧ Outlined club
        ♦ Diamond suit | ♢ Outlined diamond suit | ♩ Crotchet | ♪ Quaver | ♫ Joined quavers
        ♬ Joined semiquavers | ♭ Flat | ♮ Natural | ♯ Sharp | ☀ Sun | ☁ Cloud | ☂ Umbrella
        ☃ Snowman | ❄ Snowflake | ☄ Comet | ☽ First quarter moon | ☾ Last quarter moon
        ❤ Heavy heart
    """,
    "Objects and warnings": """
        ☎ Telephone | ✆ Telephone location | ✉ Envelope | ✂ Scissors | ✎ Pencil, pointing down
        ✏ Pencil | ✒ Nib | ✍ Writing hand | ☜ Pointing left | ☞ Pointing right | ☝ Pointing up
        ⚑ Flag | ⚠ Warning | ☠ Skull and crossbones | ☢ Radioactive | ☣ Biohazard
        ⚔ Crossed swords | ⚖ Scales | ⚙ Gear | ⚛ Atom | ☮ Peace | ☯ Yin and yang | ♀ Female
        ♂ Male
    """,
    "Faith": """
        ✝ Latin cross | ✞ Shadowed Latin cross | ✟ Outlined Latin cross | ✠ Maltese cross
        ☦ Orthodox cross | ☨ Cross of Lorraine | ☩ Cross of Jerusalem | ☥ Ankh
        ☪ Star and crescent | ✡ Star of David | ☸ Wheel of Dharma | ⚘ Flower, for remembrance
    """,
    "Chess": """
        ♔ White king | ♕ White queen | ♖ White rook | ♗ White bishop | ♘ White knight
        ♙ White pawn | ♚ Black king | ♛ Black queen | ♜ Black rook | ♝ Black bishop
        ♞ Black knight | ♟ Black pawn
    """,
}


def _read(text: str) -> list[tuple[str, str]]:
    entries = (e.strip() for line in text.splitlines() for e in line.split("|"))
    return [(e[0], e[2:]) for e in entries if e]


GROUPS: list[tuple[str, list[tuple[str, str]]]] = [(t, _read(x)) for t, x in _LIST.items()]
SYMBOLS = frozenset(s for _, group in GROUPS for s, _name in group)
# Every book font has these, and so does the font of any reading app.
EVERYDAY = frozenset("—–…“”‘’„‚«»‹›¡¿•·¦©®™§¶†‡°ªº£€$¢¥½¼¾×÷±")


def font_file() -> Path:
    return asset("fonts", "symbols", "Regular.ttf")


def need_font(pages: list[str]) -> bool:
    """If the text has a symbol that the font of the book or the reading app could lack."""
    return not (SYMBOLS - EVERYDAY).isdisjoint(html.unescape("".join(pages)))
