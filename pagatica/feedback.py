"""Builds the Report a Problem link: a GitHub issue form with only the version and OS filled in."""

from __future__ import annotations

import platform
from urllib.parse import urlencode

from . import REPOSITORY, __version__


def os_description() -> str:
    system = platform.system()
    if system == "Darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    if system == "Windows":
        build = platform.version().split(".")[-1]
        name = "11" if build.isdigit() and int(build) >= 22000 else platform.release()
        return f"Windows {name}"
    if system == "Linux":
        try:
            info = platform.freedesktop_os_release()
            return info.get("PRETTY_NAME") or f"Linux {platform.release()}"
        except OSError:
            return f"Linux {platform.release()}"
    return f"{system} {platform.release()}".strip()


def report_url(version: str = __version__, os_name: str | None = None) -> str:
    query = urlencode(
        {"template": "bug.yml", "version": version, "os": os_name or os_description()}
    )
    return f"https://github.com/{REPOSITORY}/issues/new?{query}"
