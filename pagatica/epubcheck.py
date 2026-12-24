"""Runs EPUBCheck, the official EPUB checker, from the copy bundled with its own small Java."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from . import packs
from .check import ERROR, WARNING, Issue

log = logging.getLogger(__name__)
PACK = "epubcheck.zip"
TIMEOUT = 300


class EpubCheckError(Exception):
    """EPUBCheck didn't run. The message is shown as is."""


def available() -> bool:
    return packs.available(PACK)


def _environment() -> dict[str, str]:
    env = dict(os.environ)
    # A PyInstaller build points the loader at its own libraries, which Java must not use.
    for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        original = env.pop(f"{name}_ORIG", None)
        env.pop(name, None)
        if original:
            env[name] = original
    for name in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JDK_JAVA_OPTIONS", "CLASSPATH"):
        env.pop(name, None)
    return env


def _shorten(message: str) -> str:
    message = " ".join(message.split())
    # "attribute x not allowed here; expected attribute a, b, c..." lists every allowed name.
    cut = message.find("; expected ")
    if cut > 0 and len(message) > 200:
        message = message[:cut] + "."
    return message if len(message) <= 300 else message[:297] + "…"


def parse(report: dict) -> tuple[str, list[Issue]]:
    issues = []
    for m in report.get("messages", []):
        level = {"FATAL": ERROR, "ERROR": ERROR, "WARNING": WARNING}.get(m.get("severity"))
        if level is None:
            continue
        places = m.get("locations") or [{}]
        path = (places[0].get("path") or "").replace("\\", "/")
        line = places[0].get("line", -1)
        text = f"{_shorten(m.get('message', ''))} ({m.get('ID', '')}"
        text += f", line {line})" if isinstance(line, int) and line > 0 else ")"
        more = len(places) - 1 + int(m.get("additionalLocations") or 0)
        if more > 0:
            text += f" and {more} more"
        issues.append(Issue(level, text, path or "EPUB file", "EPUBCheck"))
    return report.get("checker", {}).get("checkerVersion", ""), issues


def run(epub: Path, keep_going: Callable[[], bool] = lambda: True) -> tuple[str, list[Issue]]:
    """Returns EPUBCheck's version and what it found. keep_going() False stops it."""
    try:
        home = packs.unpacked(PACK, keep_going=keep_going)
    except packs.Stopped as exc:
        raise EpubCheckError("EPUBCheck was stopped before it finished.") from exc
    except (OSError, ValueError) as exc:
        raise EpubCheckError(f"EPUBCheck couldn't be unpacked: {exc}.") from exc
    java = home / "java" / "bin" / ("java.exe" if sys.platform == "win32" else "java")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    started = time.monotonic()
    with tempfile.TemporaryDirectory(
        prefix="pagatica-epubcheck-", ignore_cleanup_errors=True
    ) as tmp:
        out = Path(tmp) / "report.json"
        command = [str(java), "-Djava.awt.headless=true", "-jar", str(home / "epubcheck.jar")]
        command += [str(epub), "--json", str(out), "--locale", "en"]
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                env=_environment(),
                creationflags=flags,
                cwd=tmp,
            )
        except OSError as exc:
            raise EpubCheckError(f"EPUBCheck couldn't start: {exc.strerror or exc}.") from exc
        errors: list[bytes] = []
        reader = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
        reader.start()
        while process.poll() is None:
            if not keep_going() or time.monotonic() - started > TIMEOUT:
                process.kill()
                process.wait()
                raise EpubCheckError("EPUBCheck was stopped before it finished.")
            time.sleep(0.05)
        reader.join(5)
        process.stderr.close()
        try:
            report = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            detail = b"".join(errors).decode("utf-8", "replace").strip()
            log.warning(
                "EPUBCheck gave no report (exit %s): %s", process.returncode, detail[-2000:]
            )
            raise EpubCheckError("EPUBCheck stopped without a report. See the log.") from exc
    version, issues = parse(report)
    log.info(
        "EPUBCheck %s: %d messages in %.1f s", version, len(issues), time.monotonic() - started
    )
    return version, issues
