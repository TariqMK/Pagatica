"""Asks GitHub whether a newer Pagatica release exists.

Runs only when the user selects the version number. Nothing is downloaded or installed.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass

import truststore

from . import APP_NAME, REPOSITORY, __version__

LATEST_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases"
TIMEOUT = 10
USER_AGENT = f"{APP_NAME}/{__version__}"

_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
_BRANCH = re.compile(r"^v?\d+\.\d+\.\d+-[a-z0-9-]+\.\d+$")


class UpdateError(Exception):
    """The message is the finished text shown to the user."""


def display_version(version: str = __version__) -> str:
    return f"v{version}"


def parse_version(text: str) -> tuple[int, int, int] | None:
    m = _VERSION.match(text.strip())
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


@dataclass(frozen=True)
class UpdateInfo:
    current: str
    latest: str
    url: str
    notes: str

    @property
    def branch_build(self) -> bool:
        return bool(_BRANCH.match(self.current.strip()))

    @property
    def dev_build(self) -> bool:
        return parse_version(self.current) is None and not self.branch_build

    @property
    def newer(self) -> bool:
        return not self.branch_build and not self.dev_build and is_newer(self.latest, self.current)

    @property
    def offers_page(self) -> bool:
        return self.newer or self.dev_build or self.branch_build


def parse_release(data: object, current: str) -> UpdateInfo:
    unreadable = UpdateError(f"GitHub sent an answer {APP_NAME} can't read. Try again later.")
    if not isinstance(data, dict):
        raise unreadable
    tag = data.get("tag_name")
    if not isinstance(tag, str) or parse_version(tag) is None:
        raise unreadable
    url = data.get("html_url")
    if not isinstance(url, str) or not url.startswith("https://"):
        url = RELEASES_PAGE
    body = data.get("body")
    return UpdateInfo(current, tag, url, body.strip() if isinstance(body, str) else "")


def ssl_context() -> ssl.SSLContext:
    """Checks certificates with the operating system's own verifier (truststore).

    Python's own check misses Windows root certificates that Windows hasn't downloaded yet,
    and a built macOS app has no certificate file at all.
    """
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _urlopen(req, timeout):
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


def check(current: str = __version__) -> UpdateInfo:
    """Sends one GET to GitHub. Blocks, so call it off the UI thread."""
    req = urllib.request.Request(
        LATEST_URL,
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    try:
        with _urlopen(req, TIMEOUT) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError(f"No {APP_NAME} releases are published yet.") from exc
        if exc.code in (403, 429):
            raise UpdateError(
                "GitHub limits how often it can be checked. Try again in an hour."
            ) from exc
        raise UpdateError(f"GitHub answered with error {exc.code}. Try again later.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None) or exc
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise UpdateError(
                "Can't check GitHub's security certificate. Check the computer's date and time, "
                "and any antivirus or VPN that inspects web traffic."
            ) from exc
        raise UpdateError(f"Can't reach GitHub: {reason}. Check the internet connection.") from exc
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError(f"GitHub sent an answer {APP_NAME} can't read. Try again later.") from exc
    return parse_release(data, current)


def summary(info: UpdateInfo) -> tuple[str, str]:
    """Headline and detail for the result dialog."""
    current = display_version(info.current)
    latest = info.latest if info.latest.startswith("v") else f"v{info.latest}"
    if info.branch_build:
        return (
            "This is a test build.",
            f"You are running {current}. The latest release is {latest}.",
        )
    if info.dev_build:
        return (
            "This is a development build.",
            f"You are running {current}. The latest release is {latest}.",
        )
    if info.newer:
        return (
            f"{APP_NAME} {latest} is available.",
            f"You have {current}. Open the release page to download the new version.",
        )
    return f"{APP_NAME} is up to date.", f"{current} is the latest release."
