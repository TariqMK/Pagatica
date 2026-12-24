"""Makes the packs a build bundles: spelling dictionaries and EPUBCheck with its own Java.

Writes pagatica/assets/spelling/<name>.zip and pagatica/assets/epubcheck.zip (git-ignored).
The release workflow runs it before PyInstaller. Run from the repo root, after
pip install ".[bundle]". It downloads the dictionaries from two pinned GitHub commits.
"""

from __future__ import annotations

import importlib.util
import random
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "pagatica" / "assets"
RAW = "https://raw.githubusercontent.com"
LIBREOFFICE = f"{RAW}/LibreOffice/dictionaries/79195b017e6d70151337856c59e7d13d311d6630"
WELSH = f"{RAW}/techiaith/hunspell-cy/c2fc0d27706637877b6ef9e8b7ff169383f09b1e"
STAMP = (2026, 1, 1, 0, 0, 0)  # The same input always makes the same pack

# Pack name: (path to the dictionary without its ending, licence and credit files beside it)
SOURCES = {
    "af_ZA": ("af_ZA/af_ZA", ["README_af_ZA.txt"]),
    "ar": ("ar/ar", ["COPYING.txt", "README_ar.txt"]),
    "bg_BG": ("bg_BG/bg_BG", ["COPYING"]),
    "ca": ("ca/dictionaries/ca", ["../LICENSES-en.txt"]),
    "cs_CZ": ("cs_CZ/cs_CZ", ["README_en.txt"]),
    "da_DK": ("da_DK/da_DK", ["README_da_DK.txt"]),
    "de_AT": ("de/de_AT_frami", ["README_de_DE_frami.txt"]),
    "de_CH": ("de/de_CH_frami", ["README_de_DE_frami.txt"]),
    "de_DE": ("de/de_DE_frami", ["README_de_DE_frami.txt"]),
    "el_GR": ("el_GR/el_GR", ["README_el_GR.txt"]),
    "en_AU": ("en/en_AU", ["README_en_AU.txt"]),
    "en_CA": ("en/en_CA", ["README_en_CA.txt"]),
    "en_GB": ("en/en_GB", ["README_en_GB.txt"]),
    "en_US": ("en/en_US", ["README_en_US.txt"]),
    "en_ZA": ("en/en_ZA", ["README_en_ZA.txt"]),
    "es_ES": ("es/es_ES", ["LICENSE.md", "README_hunspell_es.txt"]),
    "es_MX": ("es/es_MX", ["LICENSE.md", "README_hunspell_es.txt"]),
    "et_EE": ("et_EE/et_EE", ["README_et_EE.txt"]),
    "fa_IR": ("fa_IR/fa-IR", ["LICENSE", "README_fa_IR.txt"]),
    "fr": ("fr_FR/dictionaries/fr", ["README_dict_fr.txt"]),
    "gl_ES": ("gl/gl_ES", ["README"]),
    "he_IL": ("he_IL/he_IL", ["README_he_IL.txt"]),
    "hi_IN": ("hi_IN/hi_IN", ["COPYING", "README_hi_IN.txt"]),
    "hr_HR": ("hr_HR/hr_HR", ["README_hr_HR.txt"]),
    "hu_HU": ("hu_HU/hu_HU", ["README_hu_HU.txt"]),
    "id_ID": ("id/id_ID", ["LICENSE-dict", "README-dict.adoc"]),
    "is": ("is/is", ["license.txt"]),
    "it_IT": ("it_IT/it_IT", ["README_it_IT.txt"]),
    "ko_KR": ("ko_KR/ko_KR", ["README_ko_KR.txt"]),
    "lt": ("lt_LT/lt", ["COPYING", "README"]),
    "lv_LV": ("lv_LV/lv_LV", ["license.txt", "README_lv_LV.txt"]),
    "nb_NO": ("no/nb_NO", ["README_NO.txt"]),
    "nl_NL": ("nl_NL/nl_NL", ["LICENSE.txt"]),
    "nn_NO": ("no/nn_NO", ["README_NO.txt"]),
    "pl_PL": ("pl_PL/pl_PL", ["README_en.txt"]),
    "pt_BR": ("pt_BR/pt_BR", ["README_en.txt"]),
    "pt_PT": ("pt_PT/pt_PT", ["LICENSES.txt", "README_pt_PT.txt"]),
    "ro_RO": ("ro/ro_RO", ["README_EN.txt"]),
    "ru_RU": ("ru_RU/ru_RU", ["README_ru_RU.txt"]),
    "sk_SK": ("sk_SK/sk_SK", ["LICENSE.txt", "README_en.txt"]),
    "sl_SI": ("sl_SI/sl_SI", ["README_sl_SI.txt"]),
    "sv_SE": ("sv_SE/dictionaries/sv_SE", ["../LICENSE_en_US.txt"]),
    "tr_TR": ("tr_TR/tr_TR", ["LICENSE", "README.txt"]),
    "uk_UA": ("uk_UA/uk_UA", ["README_uk_UA.txt"]),
    "vi_VN": ("vi/vi_VN", ["LICENSES-en.txt"]),
    "cy_GB": ("cy_GB", ["LICENCE", "README.md"]),
}


def fetch(url: str) -> bytes:
    """Downloads one file. GitHub can be busy for a minute (503), so it waits longer each time."""
    for wait in (2, 5, 10, 20, 40, 0):
        try:
            with urllib.request.urlopen(url, timeout=60) as reply:
                return reply.read()
        except OSError as exc:
            gone = getattr(exc, "code", None) in (401, 403, 404, 410)
            if gone or not wait:
                raise SystemExit(f"Can't download {url}: {exc}") from exc
            time.sleep(wait + random.random() * wait)
    raise AssertionError


def add(zf: zipfile.ZipFile, name: str, data: bytes, mode: int = 0o644) -> None:
    info = zipfile.ZipInfo(name, STAMP)
    info.compress_type = zf.compression
    info.external_attr = (0o100000 | mode) << 16
    zf.writestr(info, data)


def dictionary(name: str) -> int:
    out = ASSETS / "spelling" / f"{name}.zip"
    if not out.exists():
        stem, notices = SOURCES[name]
        base = WELSH if name == "cy_GB" else LIBREOFFICE
        folder = f"{base}/{stem}".rsplit("/", 1)[0]
        tmp = out.with_suffix(".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_LZMA) as zf:
            for ending in ("aff", "dic"):
                add(zf, f"{name}.{ending}", fetch(f"{base}/{stem}.{ending}"))
            for notice in notices:
                up = notice.startswith("../")
                place = folder.rsplit("/", 1)[0] if up else folder
                add(
                    zf,
                    "LICENCE-" + notice.removeprefix("../"),
                    fetch(f"{place}/{notice[3 * up :]}"),
                )
        tmp.replace(out)
    return out.stat().st_size


def package_folder(name: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.origin:
        raise SystemExit(f'{name} isn\'t installed. Run: pip install ".[bundle]"')
    return Path(spec.origin).parent


def epubcheck() -> int:
    out = ASSETS / "epubcheck.zip"
    source, java = package_folder("epubcheck"), package_folder("jdk4py") / "java-runtime"
    tmp = out.with_suffix(".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        wanted = [source / "epubcheck.jar", *(source / "lib").glob("*.jar")]
        wanted += [*source.glob("*.txt"), *(source / "licenses").glob("*")]
        for path in sorted(wanted):
            add(zf, path.relative_to(source).as_posix(), path.read_bytes())
        for path in sorted(p for p in java.rglob("*") if p.is_file()):
            mode = 0o755 if path.stat().st_mode & 0o100 else 0o644
            add(zf, f"java/{path.relative_to(java).as_posix()}", path.read_bytes(), mode)
    tmp.replace(out)
    return out.stat().st_size


def main() -> int:
    (ASSETS / "spelling").mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        total = sum(pool.map(dictionary, SOURCES))
    print(f"{len(SOURCES)} dictionaries, {total / 1e6:.1f} MB")
    print(f"EPUBCheck with Java, {epubcheck() / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
