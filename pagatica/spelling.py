"""Offline spell check with Hunspell dictionaries bundled for each language."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from . import packs
from .formatting import ALIGN_LINE

log = logging.getLogger(__name__)

# Language code -> dictionary packs. A word is right if any of them knows it.
DICTIONARIES = {
    "en": ("en_GB", "en_US"), "en-gb": ("en_GB",), "en-us": ("en_US",), "en-au": ("en_AU",),
    "en-ca": ("en_CA",), "en-ie": ("en_GB",), "en-nz": ("en_GB",), "en-za": ("en_ZA",),
    "af": ("af_ZA",), "ar": ("ar",), "bg": ("bg_BG",), "ca": ("ca",), "cs": ("cs_CZ",),
    "cy": ("cy_GB",), "da": ("da_DK",), "de": ("de_DE",), "de-at": ("de_AT",),
    "de-ch": ("de_CH",), "el": ("el_GR",), "es": ("es_ES",), "es-mx": ("es_MX",),
    "et": ("et_EE",), "fa": ("fa_IR",), "fr": ("fr",), "gl": ("gl_ES",), "he": ("he_IL",),
    "hi": ("hi_IN",), "hr": ("hr_HR",), "hu": ("hu_HU",), "id": ("id_ID",), "is": ("is",),
    "it": ("it_IT",), "ko": ("ko_KR",), "lt": ("lt",), "lv": ("lv_LV",), "nb": ("nb_NO",),
    "nl": ("nl_NL",), "nn": ("nn_NO",), "no": ("nb_NO",), "pl": ("pl_PL",), "pt": ("pt_PT",),
    "pt-br": ("pt_BR",), "ro": ("ro_RO",), "ru": ("ru_RU",), "sk": ("sk_SK",),
    "sl": ("sl_SI",), "sv": ("sv_SE",), "tr": ("tr_TR",), "uk": ("uk_UA",), "vi": ("vi_VN",),
}  # fmt: skip

# Vowel signs and points that Python doesn't count as letters: Latin, Hebrew, Arabic, Hindi.
_MARKS = "\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u0670\u0900-\u0963\u0970-\u097f\u200c\u200d"
_LETTER = rf"(?:[^\W\d_]|[{_MARKS}])"
WORD = re.compile(rf"{_LETTER}+(?:['’]{_LETTER}+)*")
# Parts of a Markdown line that aren't prose: code, addresses, picture settings, tags, notes.
NOT_PROSE = re.compile(
    r"`[^`]*`|(?<=\]\()(?:<[^>]*>|[^\s)]+)|(?<=\))\{[^}]*\}|https?://\S+|\S+@\S+\.\w+"
    r"|<[a-zA-Z/][^>]*>|\[\^[^\]]+\]|&#?\w+;"
)


def codes_for(language: str) -> tuple[str, ...]:
    """The packs for a book's language, or none if there is no dictionary for it."""
    code = language.strip().lower().replace("_", "-")
    names = DICTIONARIES.get(code) or DICTIONARIES.get(code.split("-")[0], ())
    return tuple(n for n in names if packs.available("spelling", f"{n}.zip"))


class Speller:
    """Loaded once for each language; slow to make, fast to use."""

    def __init__(self, names: tuple[str, ...]):
        import hunspell

        self.names = names
        self._dicts = []
        for name in names:
            folder = packs.unpacked("spelling", f"{name}.zip")
            self._dicts.append(hunspell.Hunspell(name, hunspell_data_dir=str(folder)))
        self._known: dict[str, bool] = {}

    @staticmethod
    def _ask(method, word: str, failed):
        try:
            return method(word)
        except (UnicodeError, ValueError):  # Letters this dictionary's encoding doesn't have
            return failed

    def right(self, word: str) -> bool:
        known = self._known.get(word)
        if known is None:
            plain = word.replace("’", "'")
            known = any(self._ask(d.spell, w, False) for d in self._dicts for w in {word, plain})
            if len(self._known) > 200_000:
                self._known.clear()
            self._known[word] = known
        return known

    def suggest(self, word: str, limit: int = 6) -> list[str]:
        plain, out = word.replace("’", "'"), []
        for d in self._dicts:
            for s in self._ask(d.suggest, plain, ()):
                s = s.replace("'", "’") if "’" in word else s
                if s not in out:
                    out.append(s)
        return out[:limit]


def mistakes(text: str, right, markdown: bool = True) -> list[tuple[int, int]]:
    """Where the words that right() doesn't know are, in one line of text."""
    if markdown and ALIGN_LINE.match(text):
        return []
    skip = [m.span() for m in NOT_PROSE.finditer(text)] if markdown else []
    found = []
    for m in WORD.finditer(text):
        word = m[0]
        a, b = m.span()
        if len(word) < 2 or (word.isupper() and len(word) > 1):
            continue  # Single letters and initials such as BBC
        if (a and text[a - 1].isdigit()) or (b < len(text) and text[b].isdigit()):
            continue  # 3rd, 10th, A4
        if any(a < y and x < b for x, y in skip):
            continue
        if not right(word):
            found.append((a, b))
    return found


class PersonalWords:
    """Words the user added, one on each line of dictionary.txt in the data folder."""

    def __init__(self, folder: Path | None):
        self.path = folder / "dictionary.txt" if folder else None
        self.words: set[str] = set()
        self.ignored: set[str] = set()  # Until the app closes
        try:
            if self.path and self.path.exists():
                lines = self.path.read_text(encoding="utf-8-sig").splitlines()
                self.words = {w.strip() for w in lines if w.strip()}
        except (OSError, UnicodeError) as exc:
            log.warning("Personal dictionary can't be read; new words last this session: %s", exc)
            self.path = None  # Never write over a file that couldn't be read

    def __contains__(self, word: str) -> bool:
        plain = word.replace("’", "'")
        return any(
            w in s
            for s in (self.words, self.ignored)
            for w in (plain, plain[:1].lower() + plain[1:])
        )

    def add(self, word: str) -> bool:
        """False if it couldn't be written; the word still counts until the app closes."""
        word = word.replace("’", "'")
        self.words.add(word)
        if not self.path:
            return False
        try:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(word + "\n")
        except OSError as exc:
            log.warning("Couldn't add a word to the personal dictionary: %s", exc)
            return False
        return True

    def ignore(self, word: str) -> None:
        self.ignored.add(word.replace("’", "'"))
