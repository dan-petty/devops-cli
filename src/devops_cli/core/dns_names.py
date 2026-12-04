"""Public Suffix List classification and DNS-label hierarchy comparison (#887).

`tldextract` and `dns.name` are imported on first use rather than at module import time.
"""

from __future__ import annotations

import functools
import ipaddress
from typing import TYPE_CHECKING, Annotated, Any, Final

from pydantic import AfterValidator, BeforeValidator, ValidationInfo

from devops_cli.exceptions.config import ConfigurationError

if TYPE_CHECKING:
    import dns.name
    from tldextract.tldextract import ExtractResult, TLDExtract

    from devops_cli.config.settings import Settings

__all__ = [
    "ConfiguredDomain",
    "OptionalConfiguredDomain",
    "blank_domain_to_none",
    "configured_domains",
    "extract_tld",
    "get_tld_extractor",
    "is_at_or_under",
    "is_public_dns_name",
    "validate_configured_domain",
]


@functools.lru_cache(maxsize=1)
def get_tld_extractor() -> TLDExtract:
    """Return the shared offline Public Suffix List extractor (no network, no disk cache)."""
    import tldextract

    return tldextract.TLDExtract(
        suffix_list_urls=(),
        fallback_to_snapshot=True,
        cache_dir=None,
    )


def extract_tld(host: str) -> ExtractResult | None:
    """Extract Public Suffix List labels for `host`, or None on CPython punycode `OverflowError`."""
    try:
        return get_tld_extractor()(host)
    except OverflowError:
        return None


@functools.lru_cache(maxsize=1)
def _special_use_psl_roots() -> tuple[dns.name.Name, dns.name.Name]:
    """Return the two IANA special-use domain roots listed in the Public Suffix List.

    - `arpa.` — Address and Routing Parameter Area (RFC 3172 / RFC 6761)
    - `onion.` — Tor Special-Use Domain Name (RFC 7686)
    """
    import dns.name

    arpa_dns_name: Final[dns.name.Name] = dns.name.from_text("arpa.")  # RFC 3172
    onion_dns_name: Final[dns.name.Name] = dns.name.from_text("onion.")  # RFC 7686
    return (arpa_dns_name, onion_dns_name)


def __getattr__(name: str) -> Any:
    """Lazily expose `ARPA_DNS_NAME` (RFC 3172) and `ONION_DNS_NAME` (RFC 7686) on first access."""
    if name == "ARPA_DNS_NAME":
        return _special_use_psl_roots()[0]
    if name == "ONION_DNS_NAME":
        return _special_use_psl_roots()[1]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _parse_ip_literal(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Return a parsed IPv4 or IPv6 address when `value` is an IP literal, or `None`."""
    clean = str(value).strip().removeprefix("[").removesuffix("]")
    try:
        return ipaddress.ip_address(clean)
    except ValueError:
        return None


@functools.lru_cache(maxsize=512)
def _parse_non_root_dns_name(value: str) -> dns.name.Name:
    """Parse `value` with IDNA 2008 and raise `dns.name.EmptyLabel` if it is the root name."""
    import dns.name

    clean = str(value).strip()
    if not clean or clean.startswith("."):
        raise dns.name.EmptyLabel
    parsed = dns.name.from_unicode(clean, idna_codec=dns.name.IDNA_2008)
    if parsed == dns.name.root:
        raise dns.name.EmptyLabel
    return parsed


def reset_dns_names_cache() -> None:
    """Clear the cached TLD extractor, special-use PSL roots, and parsed DNS names."""
    get_tld_extractor.cache_clear()
    _special_use_psl_roots.cache_clear()
    _parse_non_root_dns_name.cache_clear()


def is_public_dns_name(host: str) -> bool:
    """Return True when `host` is a valid DNS name with a registrable PSL domain outside `arpa.` and `onion.`."""
    import dns.exception

    clean = str(host).strip()
    if not clean or _parse_ip_literal(clean) is not None:
        return False
    try:
        parsed = _parse_non_root_dns_name(clean)
    except dns.exception.DNSException:
        return False
    extracted = extract_tld(clean.lower())
    if extracted is None or not extracted.top_domain_under_public_suffix:
        return False
    return not any(parsed.is_subdomain(root) for root in _special_use_psl_roots())


def is_at_or_under(host: str, domain: str) -> bool:
    """Return True when `host` is at or under `domain` on DNS label boundaries, or equal IPs."""
    host_ip = _parse_ip_literal(host)
    domain_ip = _parse_ip_literal(domain)
    if host_ip is not None or domain_ip is not None:
        if host_ip is None:
            _parse_non_root_dns_name(host)
        if domain_ip is None:
            _parse_non_root_dns_name(domain)
        return host_ip is not None and host_ip == domain_ip
    host_name = _parse_non_root_dns_name(host)
    domain_name = _parse_non_root_dns_name(domain)
    return host_name.is_subdomain(domain_name)


_SETTINGS_KEY_BY_MODEL_TITLE: Final[dict[str, str]] = {
    "KubernetesConfig": "k8s.domain",
    "CloudflareConfig": "cloudflare.domain",
}


def configured_domains(settings: Settings) -> dict[str, str]:
    """The domain of each of `k8s.domain` and `cloudflare.domain` that `settings` sets, by settings
    key, in that order. The setting keeps the text of the config, so dnspython gives each domain as
    a host name spells it: ASCII, with no blank space and no final dot (` example.net. ` gives
    `example.net`, `bücher.example` gives `xn--bcher-kva.example`)."""
    values = {
        _SETTINGS_KEY_BY_MODEL_TITLE["KubernetesConfig"]: settings.k8s.domain,
        _SETTINGS_KEY_BY_MODEL_TITLE["CloudflareConfig"]: settings.cloudflare.domain,
    }
    return {
        key: _parse_non_root_dns_name(value).to_text(omit_final_dot=True)
        for key, value in values.items()
        if value
    }


def validate_configured_domain(value: str, info: ValidationInfo) -> str:
    """Validate the `k8s.domain` or `cloudflare.domain` setting, refusing root, leading dot, and invalid DNS labels."""
    import dns.exception

    try:
        _parse_non_root_dns_name(value)
    except dns.exception.DNSException as exc:
        settings_key = _SETTINGS_KEY_BY_MODEL_TITLE[(info.config or {})["title"]]
        raise ConfigurationError(f"Invalid domain in {settings_key}: {value!r}") from exc
    return value


def blank_domain_to_none(value: Any) -> Any:
    """Normalize blank or whitespace-only scalar domain strings to `None` before validation."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


ConfiguredDomain = Annotated[str, AfterValidator(validate_configured_domain)]
OptionalConfiguredDomain = Annotated[ConfiguredDomain | None, BeforeValidator(blank_domain_to_none)]
