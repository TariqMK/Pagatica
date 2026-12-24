import pytest

from pagatica import packs, spelling
from pagatica.spelling import DICTIONARIES, PersonalWords, codes_for, mistakes

BUILT = packs.available("spelling", "en_GB.zip")
needs_packs = pytest.mark.skipif(not BUILT, reason="run scripts/bundle_tools.py first")


@pytest.fixture(autouse=True)
def _data(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.getbasetemp() / "tools-data"
    monkeypatch.setattr(packs, "data_dir", lambda: root)


def found(text, markdown=True):
    return [text[a:b] for a, b in mistakes(text, lambda w: False, markdown)]


def test_only_prose_is_checked():
    text = 'Some `code` ![alt](pic.png "cap"){.left} BBC 3rd a [^note] https://x.org me@x.org'
    assert found(text) == ["Some", "alt", "cap"]


def test_words_keep_apostrophes_and_marks():
    assert found("don’t rock'n'roll") == ["don’t", "rock'n'roll"]
    assert found("हिन्दी में", False) == ["हिन्दी", "में"]


def test_personal_words(tmp_path):
    p = PersonalWords(tmp_path)
    assert p.add("Pagatica’s")
    p.ignore("zzz")
    again = PersonalWords(tmp_path)
    assert "Pagatica's" in again and "zzz" not in again and "zzz" in p


def test_unreadable_personal_words_are_kept(tmp_path):
    path = tmp_path / "dictionary.txt"
    path.write_bytes(b"\xff\xfe\x00bad")
    p = PersonalWords(tmp_path)
    assert not p.add("word")
    assert "word" in p and path.read_bytes() == b"\xff\xfe\x00bad"


@needs_packs
def test_languages():
    assert codes_for("en-GB") == ("en_GB",)
    assert codes_for("en") == ("en_GB", "en_US")
    assert codes_for("pt-AO") == ("pt_PT",)
    assert codes_for("ur") == codes_for("ja") == ()


SAMPLES = {
    "en_GB": ("colour", "colur"), "en_US": ("color", "colur"), "fr": ("maison", "maisson"),
    "de_DE": ("Straße", "Strasze"), "es_ES": ("mañana", "manyana"), "ar": ("كتاب", "كتابببب"),
    "he_IL": ("שלום", "שלוםםם"), "hi_IN": ("भारत", "भारततत"), "ru_RU": ("книга", "кнега"),
    "pl_PL": ("książka", "ksionżka"), "tr_TR": ("kitap", "kitapq"), "cy_GB": ("llyfr", "llyfrr"),
    "ko_KR": ("사람", "사럄"), "el_GR": ("βιβλίο", "βιβλλίο"), "sv_SE": ("bok", "bokkq"),
}  # fmt: skip


@needs_packs
@pytest.mark.parametrize("name", sorted({n for g in DICTIONARIES.values() for n in g}))
def test_every_dictionary_loads(name):
    speller = spelling.Speller((name,))
    right, wrong = SAMPLES.get(name, (None, None))
    if right:
        assert speller.right(right)
        assert not speller.right(wrong)
    if name not in ("ko_KR", "uk_UA"):  # These accept any word in Latin letters
        assert not speller.right("qxzqxzq")
    speller.suggest("qxz")
