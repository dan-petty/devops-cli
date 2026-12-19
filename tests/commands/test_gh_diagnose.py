"""`devops gh diagnose` reports the GitHub core rate budget and probes github.com (#10641).

The default mode reads `GET /rate_limit` through the GitHub session and prints the core budget.
Its failure exits are `rate_limit_exhausted` and `github_status=<status>`.
"""

from __future__ import annotations

import ssl
from collections.abc import Callable
from typing import Any, NoReturn

import httpcore2
import pytest

from devops_cli.config.constants import CONST_GITHUB_HOST
from tests.support.fakes.dial import record_connects
from tests.support.fakes.dns import PUBLIC_ADDRESS, DnsFake
from tests.support.fakes.github import API, GitHubApiFake, github_json
from tests.support.fakes.http import WebFake
from tests.support.github_identity import PINNED_GITHUB_TOKEN

RATE_LIMIT_PATH = "/rate_limit"
RATE_LIMIT_URL = f"{API}{RATE_LIMIT_PATH}"
GITHUB_URL = "https://github.com/"


def _budget(limit: int = 5000, remaining: int = 42) -> Any:
    """One `GET /rate_limit` answer with the core figures that the arguments give."""
    core = {"limit": limit, "remaining": remaining, "reset": 1767225600}
    return github_json({"resources": {"core": core}})


def test_the_budget_report_prints_the_core_limit_and_remaining(
    github_api: GitHubApiFake, cli: Callable[..., Any]
) -> None:
    """`devops gh diagnose` prints the core limit and remaining count and exits 0."""
    github_api.route("GET", RATE_LIMIT_PATH, _budget(5000, 42))

    result = cli("gh", "diagnose")

    assert (
        result.exit_code,
        "auth=session core.limit=5000 core.remaining=42" in result.stdout,
        github_api.requested,
    ) == (0, True, [f"GET {RATE_LIMIT_URL}"]), result.output


def test_an_exhausted_core_budget_prints_the_exhausted_token_and_exits_one(
    github_api: GitHubApiFake, cli: Callable[..., Any]
) -> None:
    """A core remaining count of 0 prints `auth=session rate_limit_exhausted` and exits 1."""
    github_api.route("GET", RATE_LIMIT_PATH, _budget(5000, 0))

    result = cli("gh", "diagnose")

    assert (
        result.exit_code,
        "auth=session rate_limit_exhausted" in result.stdout,
    ) == (1, True), result.output


def test_a_rate_limit_rejection_prints_the_github_status_and_exits_one(
    github_api: GitHubApiFake, cli: Callable[..., Any]
) -> None:
    """A 403 rate-limit answer prints `auth=session github_status=403` and exits 1."""
    github_api.route(
        "GET",
        RATE_LIMIT_PATH,
        github_json({"message": "API rate limit exceeded for integration ID 1."}, status=403),
    )

    result = cli("gh", "diagnose")

    assert (
        result.exit_code,
        "auth=session github_status=403" in result.stdout,
    ) == (1, True), result.output


def test_the_dry_run_lists_the_rate_limit_request_and_sends_nothing(
    github_api: GitHubApiFake, cli: Callable[..., Any]
) -> None:
    """`--dry-run` lists `GET https://api.github.com/rate_limit`, sends nothing and exits 0."""
    result = cli("gh", "diagnose", "--dry-run")

    assert (
        result.exit_code,
        f"GET {RATE_LIMIT_URL}" in result.stdout,
        github_api.requested,
    ) == (0, True, []), result.output


# The probe mode: one attempt for each phase, in order DNS, TCP, TLS and HTTP, with no credential.


def test_a_failed_dns_lookup_prints_the_dns_phase_and_dials_nothing(
    dns: DnsFake, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """A failed lookup of github.com prints `auth=none phase=dns`, makes no dial and exits 1."""
    recorder = record_connects(monkeypatch, [])

    result = cli("gh", "diagnose", "--probe-only")

    assert (
        result.exit_code,
        "auth=none phase=dns" in result.stdout,
        recorder.dialled,
        len(dns.lookups_of(CONST_GITHUB_HOST)),
    ) == (1, True, [], 1), result.output


def test_a_failed_tcp_dial_prints_the_tcp_phase_and_runs_no_handshake(
    dns: DnsFake, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """A failed dial prints `auth=none phase=tcp`, runs no TLS handshake and exits 1."""
    dns.add(CONST_GITHUB_HOST, PUBLIC_ADDRESS)
    recorder = record_connects(monkeypatch, [])
    recorder.connect_error = httpcore2.ConnectError("connection refused")

    result = cli("gh", "diagnose", "--probe-only")

    assert (
        result.exit_code,
        "auth=none phase=tcp" in result.stdout,
        recorder.dialled,
        recorder.tls,
    ) == (1, True, [(PUBLIC_ADDRESS, 443)], []), result.output


def test_a_failed_tls_handshake_prints_the_tls_phase(
    dns: DnsFake, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """An `ssl.SSLError` in the one handshake prints `auth=none phase=tls` and exits 1."""
    dns.add(CONST_GITHUB_HOST, PUBLIC_ADDRESS)
    recorder = record_connects(monkeypatch, [])
    recorder.tls_error = ssl.SSLError("handshake failure")

    result = cli("gh", "diagnose", "--probe-only")

    assert (
        result.exit_code,
        "auth=none phase=tls" in result.stdout,
        len(recorder.tls),
        recorder.tls[0][0],
    ) == (1, True, 1, CONST_GITHUB_HOST), result.output


def test_an_http_timeout_prints_the_http_phase_after_one_request(
    web: WebFake, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """A timed-out GET prints `auth=none phase=http` after exactly one request and exits 1."""
    record_connects(monkeypatch, [])
    web.time_out(GITHUB_URL)

    result = cli("gh", "diagnose", "--probe-only")

    assert (
        result.exit_code,
        "auth=none phase=http" in result.stdout,
        web.requested,
    ) == (1, True, [GITHUB_URL]), result.output


def test_the_probe_needs_no_credential_and_prints_the_ok_phase(
    web: WebFake,
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    no_github_identity: None,
) -> None:
    """The probe opens no GitHub session, reads no token and prints `auth=none phase=ok`."""
    from devops_cli.github import session as session_module

    for variable in (
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY",
        "DEVOPS_CLI_SERVICE_GITHUB_APP_INSTALLATION_IDS",
        "DEVOPS_CLI_RENOVATE_GITHUB_APP_PRIVATE_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)

    def refuse_session() -> NoReturn:
        raise AssertionError("the probe opened a GitHub session")

    monkeypatch.setattr(session_module, "get_github_session", refuse_session)
    recorder = record_connects(monkeypatch, [])
    web.answer(GITHUB_URL, 200, body="ok")

    result = cli("gh", "diagnose", "--probe-only")

    assert (
        result.exit_code,
        "auth=none phase=ok" in result.stdout,
        web.requested,
        len(recorder.tls),
        PINNED_GITHUB_TOKEN in result.output,
        "authorization" in web.recorded[0].headers,
    ) == (0, True, [GITHUB_URL], 1, False, False), result.output


def test_the_probe_dry_run_lists_the_probe_and_makes_no_lookup_dial_or_request(
    web: WebFake, dns: DnsFake, monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """`--probe-only --dry-run` lists `GET https://github.com/`, makes no call and exits 0."""
    recorder = record_connects(monkeypatch, [])

    result = cli("gh", "diagnose", "--probe-only", "--dry-run")

    assert (
        result.exit_code,
        f"GET {GITHUB_URL}" in result.stdout,
        dns.lookups,
        recorder.dialled,
        web.requested,
    ) == (0, True, [], [], []), result.output
