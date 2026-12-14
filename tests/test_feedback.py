"""Tests for the Report a Problem link."""

from urllib.parse import parse_qs, urlsplit

from pagatica.feedback import report_url


def test_report_url_has_only_version_and_os():
    url = report_url("0.0.0.dev0", "macOS 27.2")
    parts = urlsplit(url)
    assert parts.netloc == "github.com" and parts.path == "/TariqMK/Pagatica/issues/new"
    assert parse_qs(parts.query) == {
        "template": ["bug.yml"],
        "version": ["0.0.0.dev0"],
        "os": ["macOS 27.2"],
    }
    assert "macOS+27.2" in url
