"""Tests for the log file: trimming, privacy, the session header and View Logs."""

import logging
import sys
import threading
from pathlib import Path

import pytest

from pagatica import app_log


def test_trim_keeps_newest_whole_lines(tmp_path):
    path = tmp_path / "Pagatica.log"
    path.write_bytes(b"".join(f"line {i:05d}\n".encode() for i in range(2000)))
    handler = app_log.TrimmedFileHandler(path, max_bytes=5000, keep_bytes=1000)
    handler.close()
    text = path.read_text()
    assert text.startswith("--- older entries removed ---\nline ")
    assert text.endswith("line 01999\n") and len(text) < 1100


def test_trim_happens_while_writing(tmp_path):
    path = tmp_path / "Pagatica.log"
    handler = app_log.TrimmedFileHandler(path, max_bytes=2000, keep_bytes=500)
    logger = logging.getLogger("test.trim")
    logger.addHandler(handler)
    for i in range(200):
        logger.warning("entry %d", i)
    logger.removeHandler(handler)
    handler.close()
    assert path.stat().st_size < 2100 and "entry 199" in path.read_text()


@pytest.mark.parametrize(
    ("home", "text", "expected"),
    [
        ("/Users/ada", "File /Users/ada/Books/a.md", "File ~/Books/a.md"),
        (r"C:\Users\Ada", r"c:\users\ada\Books and C:/Users/Ada/x", r"~\Books and ~/x"),
    ],
)
def test_home_folder_hidden(home, text, expected):
    assert app_log.hide_home(text, home) == expected


def test_formatter_hides_home_in_tracebacks():
    home = str(Path.home())
    try:
        raise ValueError(f"bad file {home}/secret.md")
    except ValueError:
        record = logging.LogRecord(
            "pagatica.export", logging.ERROR, __file__, 1, "Failed", None, sys.exc_info()
        )
    out = app_log.PrivateFormatter().format(record)
    assert home not in out and "~/secret.md" in out and "[export]" in out


def test_header_names_version_build_and_os():
    text = "\n".join(app_log.header_lines())
    assert "Pagatica v0.0.0.dev0 (development, from source)" in text and "OS: " in text


@pytest.mark.parametrize(
    ("version", "kind"),
    [("1.2.3", "release"), ("1.5.0-new-sync.1", "branch build"), ("0.0.0.dev0", "development")],
)
def test_build_kind(version, kind):
    assert app_log.build_kind(version).startswith(kind)


def test_previous_session_without_end_is_detected(tmp_path):
    path = tmp_path / "Pagatica.log"
    path.write_text(
        f"{app_log.SEPARATOR}\nstart\n{app_log.SESSION_ENDED}\n{app_log.SEPARATOR}\nstart\n"
    )
    assert not app_log.previous_session_ended(path)
    path.write_text(f"{app_log.SEPARATOR}\nstart\n{app_log.SESSION_ENDED}\n")
    assert app_log.previous_session_ended(path)


def test_errors_on_any_thread_reach_the_log(tmp_path):
    root = logging.getLogger()
    old = list(root.handlers)
    path = app_log.setup(tmp_path)
    try:
        try:
            raise RuntimeError("main thread boom")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())

        def worker():
            raise RuntimeError("worker boom")

        t = threading.Thread(target=worker, name="export")
        t.start()
        t.join()
        app_log.flush()
        text = path.read_text()
        assert "main thread boom" in text and "worker boom" in text and "Traceback" in text
    finally:
        for h in root.handlers[:]:
            if h not in old:
                root.removeHandler(h)
                h.close()
        sys.excepthook = sys.__excepthook__
        threading.excepthook = threading.__excepthook__
        app_log._state.update(path=None, ended=False)


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("darwin", ["open", "-R"]),
        ("win32", ["explorer"]),
        ("linux", ["xdg-open"]),
    ],
)
def test_reveal_command(monkeypatch, platform, expected):
    monkeypatch.setattr(app_log.sys, "platform", platform)
    cmd = app_log.reveal_command(Path("/data/Pagatica.log"))
    assert cmd[: len(expected)] == expected


def test_reveal_reports_failure(monkeypatch, tmp_path):
    def boom(*_a, **_k):
        raise OSError("no file manager")

    monkeypatch.setattr(app_log.subprocess, "Popen", boom)
    assert app_log.reveal(tmp_path / "Pagatica.log") is False
