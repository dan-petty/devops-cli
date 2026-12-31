"""URL parsing and origin resolution using sending client parsers."""

from __future__ import annotations

import ipaddress
import urllib.parse
from typing import TYPE_CHECKING, Final

import httpx2

from devops_cli.config.constants import CONST_PROSE_TRAILING_PUNCTUATION, CONST_URL_CANDIDATE_RE

if TYPE_CHECKING:
    from urllib.parse import SplitResult

# A character that ends a URL in prose or in Markdown, and so is not a part of the URL.
_URL_END: Final[str] = "`<>\"'"


def get_url_origin(value: str) -> httpx2.Origin | None:
    """Return the HTTP origin for a URL, or None if unparseable or not absolute."""
    clean = value.strip()
    try:
        return httpx2.URL(clean).origin
    except ValueError, httpx2.InvalidURL:
        return None


def url_candidates(text: str) -> list[str]:
    """Each text in `text` that starts with a scheme and `://`, in its order. A candidate ends at
    a quote, a backtick or an angle bracket, and prose punctuation after it is not a part of it.
    No parser has read a candidate: the caller parses it with `urlsplit`, which can refuse it."""
    candidates: list[str] = []
    for candidate in CONST_URL_CANDIDATE_RE.findall(text):
        end = min((i for i, char in enumerate(candidate) if char in _URL_END), default=None)
        candidates.append(candidate[:end].rstrip(CONST_PROSE_TRAILING_PUNCTUATION))
    return candidates


def validate_http_url(value: str) -> str | None:
    """Return `value` when it is an HTTP or HTTPS URL with a host, else None.

    The check reads the URL only and sends no request. It validates with the `HttpUrlStr` type
    that `ai.ollama_urls` uses, so the `--servers` check and the model endpoint check refuse the
    same URLs.
    """
    from pydantic import TypeAdapter, ValidationError

    from devops_cli.config.settings import HttpUrlStr

    try:
        return TypeAdapter(HttpUrlStr).validate_python(value)
    except ValidationError:
        return None


def _bracket_bare_ipv6(s: str) -> str:
    """Bracket bare IPv6 address literal if valid, else return unchanged."""
    try:
        ip = ipaddress.ip_address(s)
        if isinstance(ip, ipaddress.IPv6Address):
            return f"[{ip}]"
    except ValueError:
        pass
    return s


def _has_empty_port(netloc: str) -> bool:
    """Check if netloc ends with a colon or has an empty port component."""
    return netloc.endswith(":")


def _resolve_netloc_fallback(s: str, parsed: SplitResult) -> SplitResult:
    """Apply //netloc fallback when urlsplit(s) found no netloc."""
    fallback = urllib.parse.urlsplit(f"//{s}")
    if parsed.scheme:
        try:
            has_port = fallback.port is not None
        except ValueError:
            has_port = True
        if has_port:
            return fallback
        return parsed
    return fallback


def read_url_or_authority(s: str) -> SplitResult | None:
    """Parse a URL or bare authority (host[:port]) into a SplitResult with a valid host."""
    if not isinstance(s, str):
        return None
    try:
        clean = _bracket_bare_ipv6(s)
        parsed = urllib.parse.urlsplit(clean)

        if not parsed.netloc:
            parsed = _resolve_netloc_fallback(clean, parsed)

        if parsed.netloc and _has_empty_port(parsed.netloc):
            return None

        host = parsed.hostname
        if not host:
            return None
        return parsed
    except ValueError:
        return None


def extract_domain_target(s: str) -> str | None:
    """Extract the hostname from a URL or bare host:port string."""
    parsed = read_url_or_authority(s)
    if parsed is None:
        return None
    try:
        return parsed.hostname
    except ValueError:
        return None


def append_path(base: httpx2.URL | str, reference: str) -> httpx2.URL:
    """Append a relative path reference to a base URL without losing trailing path components."""
    url = httpx2.URL(base) if isinstance(base, str) else base
    if not reference:
        return url
    raw_path = url.raw_path
    if not raw_path.endswith(b"/"):
        raw_path = raw_path + b"/"
    base_with_slash = url.copy_with(raw_path=raw_path)
    rel = "./" + reference.lstrip("/")
    return base_with_slash.join(rel)


def service_base_url(base_url: str, setting_name: str) -> str:
    """Return the base URL of a configured HTTP service, with a lowercase scheme and no end slash.

    Raise ConfigurationError, which names `setting_name`, when the URL does not have the http or
    https scheme and a host. A `k8s://` address is such a URL. The check reads only the URL and
    makes no lookup: the client checks the address that it dials at the connect.
    """
    from devops_cli.exceptions.config import ConfigurationError

    clean = (base_url or "").strip().rstrip("/")
    try:
        parts = urllib.parse.urlsplit(clean)
        scheme = parts.scheme.lower()
        hostname = parts.hostname
        _ = parts.port
    except ValueError as exc:
        raise ConfigurationError(
            f"Invalid {setting_name} '{base_url}': must have http or https scheme, host and valid port",
            key=setting_name,
        ) from exc
    if scheme not in ("http", "https") or not parts.netloc or not hostname:
        raise ConfigurationError(
            f"Invalid {setting_name} '{base_url}': must have http or https scheme and host",
            key=setting_name,
        )
    return urllib.parse.urlunsplit(
        (scheme, parts.netloc, parts.path, parts.query, parts.fragment)
    ).rstrip("/")


__all__ = [
    "append_path",
    "extract_domain_target",
    "get_url_origin",
    "read_url_or_authority",
    "service_base_url",
    "validate_http_url",
]
