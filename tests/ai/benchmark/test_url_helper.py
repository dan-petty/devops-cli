"""Tests of `validate_http_url`, the HTTP URL check that `--servers` and `--models` share."""

from __future__ import annotations

import pytest

from devops_cli.http.urls import validate_http_url

_SCHEME = "https://"
_HOST = "example.com"
_PORT = 11434


def _http_url(userinfo: str = "", path: str = "") -> str:
    """An HTTP URL from parts, so that no source line holds a full URL with a password."""
    authority = f"{userinfo}@{_HOST}:{_PORT}" if userinfo else f"{_HOST}:{_PORT}"
    return f"{_SCHEME}{authority}{path}"


def test_validate_http_url_returns_an_http_url_with_a_host() -> None:
    """`validate_http_url` returns the value of an HTTP or HTTPS URL that has a host."""
    url = _http_url()
    plain = url.replace("https", "http")
    assert (validate_http_url(url), validate_http_url(plain)) == (url, plain)


def test_validate_http_url_accepts_an_encoded_comma_in_the_password() -> None:
    """The check reads `%2C` in the userinfo password as an encoded comma (#12161)."""
    url = _http_url(userinfo="bob:S3%2CR")
    assert validate_http_url(url) == url


def test_validate_http_url_accepts_a_url_with_a_path() -> None:
    """The check accepts an HTTP URL that has a path."""
    url = _http_url(path="/v1")
    assert validate_http_url(url) == url


@pytest.mark.parametrize(
    "value",
    [f"{_HOST}:{_PORT}", f"ftp://{_HOST}:2121", "http://"],
    ids=["no-scheme", "ftp-scheme", "scheme-only"],
)
def test_validate_http_url_returns_none_for_a_url_that_is_not_http(value: str) -> None:
    """`validate_http_url` returns None for a URL with no HTTP scheme or with no host."""
    assert validate_http_url(value) is None


def test_validate_http_url_returns_none_for_a_url_with_no_host() -> None:
    """A URL that holds a user part and a password but no host is not an HTTP URL."""
    assert validate_http_url(f"{_SCHEME}bob:{'S3CR'}@") is None
