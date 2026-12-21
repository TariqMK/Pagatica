"""Tests for the update check, with the network stubbed out."""

import io
import json
import ssl
import urllib.error

import pytest
import truststore

from pagatica import update_check as uc


@pytest.mark.parametrize(
    ("text", "parsed"),
    [
        ("v1.2.3", (1, 2, 3)),
        ("0.10.0", (0, 10, 0)),
        ("0.0.0.dev0", None),
        ("1.5.0-new-sync.1", None),
        ("v1.2", None),
    ],
)
def test_parse_version(text, parsed):
    assert uc.parse_version(text) == parsed


def test_is_newer_compares_numbers():
    assert uc.is_newer("0.10.0", "0.9.0")
    assert not uc.is_newer("v1.0.0", "1.0.0")
    assert not uc.is_newer("v2.0.0", "0.0.0.dev0")


def release(**over):
    data = {
        "tag_name": "v1.4.0",
        "html_url": "https://github.com/x/y/releases/tag/v1.4.0",
        "body": " Notes ",
    }
    data.update(over)
    return data


@pytest.mark.parametrize(
    ("current", "headline"),
    [
        ("1.3.0", "Pagatica v1.4.0 is available."),
        ("1.4.0", "Pagatica is up to date."),
        ("0.0.0.dev0", "This is a development build."),
        ("1.5.0-new-sync.1", "This is a test build."),
    ],
)
def test_summary_cases(current, headline):
    info = uc.parse_release(release(), current)
    assert uc.summary(info)[0] == headline
    assert info.notes == "Notes"


def test_url_must_be_https():
    assert uc.parse_release(release(html_url="http://evil"), "1.0.0").url == uc.RELEASES_PAGE
    assert uc.parse_release(release(html_url=None), "1.0.0").url == uc.RELEASES_PAGE


@pytest.mark.parametrize("data", [[], {"tag_name": "latest"}, {"tag_name": 3}])
def test_unreadable_release(data):
    with pytest.raises(uc.UpdateError, match="can't read"):
        uc.parse_release(data, "1.0.0")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_check_sends_one_request_with_os_certificates(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout, context):
        seen.update(
            url=req.full_url, headers=dict(req.header_items()), timeout=timeout, context=context
        )
        return FakeResponse(json.dumps(release()).encode())

    monkeypatch.setattr(uc.urllib.request, "urlopen", fake_urlopen)
    info = uc.check("1.3.0")
    assert info.newer and seen["url"] == uc.LATEST_URL and seen["timeout"] == 10
    assert seen["headers"]["User-agent"].startswith("Pagatica/")
    ctx = seen["context"]
    assert isinstance(ctx, truststore.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (urllib.error.HTTPError("u", 404, "x", {}, None), "No Pagatica releases"),
        (urllib.error.HTTPError("u", 403, "x", {}, None), "Try again in an hour"),
        (urllib.error.HTTPError("u", 500, "x", {}, None), "error 500"),
        (urllib.error.URLError("no route"), "Can't reach GitHub: no route"),
        (TimeoutError("timed out"), "Can't reach GitHub"),
    ],
)
def test_check_errors(monkeypatch, error, message):
    def fail(*_a, **_k):
        raise error

    monkeypatch.setattr(uc.urllib.request, "urlopen", fail)
    with pytest.raises(uc.UpdateError, match=message):
        uc.check("1.0.0")


def test_certificate_error_does_not_blame_the_connection(monkeypatch):
    def fail(*_a, **_k):
        raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))

    monkeypatch.setattr(uc.urllib.request, "urlopen", fail)
    with pytest.raises(uc.UpdateError) as caught:
        uc.check("1.0.0")
    message = str(caught.value)
    assert "security certificate" in message and "date and time" in message
    assert "internet connection" not in message


def test_check_bad_json(monkeypatch):
    monkeypatch.setattr(uc.urllib.request, "urlopen", lambda *a, **k: FakeResponse(b"<html>"))
    with pytest.raises(uc.UpdateError, match="can't read"):
        uc.check("1.0.0")
