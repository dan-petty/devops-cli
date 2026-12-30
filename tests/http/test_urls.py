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
