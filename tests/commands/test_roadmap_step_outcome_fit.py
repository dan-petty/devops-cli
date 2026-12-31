"""CLI tests for `devops roadmap step outcome-fit` (#9117)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_a_loki_url_with_no_host_is_refused_naming_the_option(cli: Cli, web: WebFake) -> None:
    """`--loki-url https:/example.org` stops before a request, naming `--loki-url`."""
    result = cli(
        "roadmap",
        "step",
        "outcome-fit",
        "--repo",
        "example/project",
        "--loki-url",
        "https:/example.org",
    )

    assert (result.exit_code, web.sent) == (1, [])
    assert "Invalid --loki-url" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output
