"""Tests for URL validation, SSRF prevention, and safe redirect handling."""

from __future__ import annotations

import pytest
import requests

from backend.security.url_validator import UnsafeURLError, safe_fetch, validate_public_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "not-a-url",
        "ftp://example.com/file",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
        "http://localhost/admin",
        "http://127.0.0.1:8080/",
        "http://0.0.0.0/",
        "http://[::1]/",
        "http://10.0.0.5/",
        "http://172.16.10.2/",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "https://metadata.internal/token",
        "https://printer.local/",
    ],
)
def test_blocks_unsafe_and_private_urls(bad_url: str) -> None:
    with pytest.raises(UnsafeURLError):
        validate_public_url(bad_url)


def test_blocks_hostname_resolving_to_private_ip() -> None:
    def fake_private_resolver(_host: str) -> list[str]:
        return ["10.20.30.40"]

    with pytest.raises(UnsafeURLError):
        validate_public_url("https://rebind.example.com", resolver=fake_private_resolver)


def test_allows_valid_public_url_and_strips_fragment() -> None:
    def fake_public_resolver(_host: str) -> list[str]:
        return ["93.184.216.34"]

    normalized = validate_public_url(
        "HTTPS://Example.COM:443/docs/page#section",
        resolver=fake_public_resolver,
    )
    assert normalized == "https://example.com/docs/page"


def test_safe_fetch_blocks_redirect_to_localhost(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        status_code = 302
        headers = {"Location": "http://127.0.0.1:5000/secret"}
        encoding = "utf-8"

        def close(self) -> None:
            pass

    session = requests.Session()
    monkeypatch.setattr(session, "request", lambda *a, **kw: FakeResponse())

    with pytest.raises(UnsafeURLError):
        safe_fetch(session, "https://93.184.216.34/start", skip_ssrf_check=False)
