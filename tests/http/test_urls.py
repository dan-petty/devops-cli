"""Tests of the shared service URL check in `devops_cli.http.urls`."""

from __future__ import annotations

import pytest

from devops_cli.exceptions.config import ConfigurationError
from devops_cli.http.urls import service_base_url


def test_service_base_url_refuses_a_url_with_no_host_naming_the_setting() -> None:
    """`service_base_url` refuses `https:/example.org` and names the setting."""
    with pytest.raises(ConfigurationError) as exc_info:
        service_base_url("https:/example.org", "--gateway-url")

    error = exc_info.value
    assert (error.exit_code, error.error_code, error.details.get("key")) == (
        1,
        "CONFIGURATION_ERROR",
        "--gateway-url",
    )
    assert "Invalid --gateway-url" in str(error)
    assert "must have http or https scheme and host" in str(error)


@pytest.mark.parametrize("value", ["http://example.com:abc", "http://example.com:99999"])
def test_service_base_url_refuses_an_invalid_port_naming_the_setting(value: str) -> None:
    """`service_base_url` refuses a port that is not an integer from 0 to 65535."""
    with pytest.raises(ConfigurationError) as exc_info:
        service_base_url(value, "--gateway-url")

    error = exc_info.value
    assert (error.exit_code, error.error_code, error.details.get("key")) == (
        1,
        "CONFIGURATION_ERROR",
        "--gateway-url",
    )
    assert "Invalid --gateway-url" in str(error)


def test_service_base_url_refuses_an_open_ipv6_bracket_naming_the_setting() -> None:
    """`service_base_url` refuses `http://[2001:db8::1` with a typed configuration error."""
    with pytest.raises(ConfigurationError) as exc_info:
        service_base_url("http://[2001:db8::1", "--gateway-url")

    error = exc_info.value
    assert (error.exit_code, error.error_code, error.details.get("key")) == (
        1,
        "CONFIGURATION_ERROR",
        "--gateway-url",
    )
    assert "Invalid --gateway-url" in str(error)


def test_service_base_url_returns_a_hosted_url_with_a_lowercase_scheme_and_no_end_slash() -> None:
    """A URL with a host, a scheme and a valid port keeps its current result."""
    url = service_base_url("https://example.org:3100/base/", "--loki-url")

    assert url == "https://example.org:3100/base"
