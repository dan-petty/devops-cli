"""Unit tests for GitHub rate limiter and request pacing subsystem.

Verifies the simple delay formula:
    request delay = time in seconds until next quota reset for this subcommand / remaining requests
and mandatory pause enforcement.
"""

from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import threading
import time
from collections.abc import Generator, Iterator

# The pool models independent callers: a worker must not inherit the context of the test.
from concurrent.futures import ThreadPoolExecutor  # noqa: TID251
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import pytest

from devops_cli.core import process
from devops_cli.core.process import get_process_runner, reset_process_runner, set_process_runner
from devops_cli.exceptions.git import (
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnauthenticatedError,
    GitHubUnreadError,
)
from devops_cli.github.rate_limiter import (
    GitHubRateLimiter,
    QuotaState,
    calculate_request_delay,
    get_github_rate_limiter,
    github_waits_end_by,
    reset_github_rate_limiter,
    run_gh,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.github_identity import faked_children, token_seen

pytestmark = pytest.mark.live("git")


@pytest.fixture(autouse=True)
def _rate_limiter_process_fake(process_fake: ProcessFake) -> ProcessFake:
    return process_fake


@pytest.fixture(autouse=True)
def isolate_rate_limiter(clock: ClockFake) -> Generator[None]:
    """Ensure global rate limiter singleton is reset before and after each test."""
    reset_github_rate_limiter()
    limiter = get_github_rate_limiter()
    now = time.time()
    for res in ("core", "graphql", "search", "code_search", "code_scanning_autofix"):
        limiter.update_quota(res, remaining=5000, limit=5000, reset_epoch=now + 3600.0)
    yield
    reset_github_rate_limiter()


def test_calculate_request_delay_user_spec_98_of_100() -> None:
    """Verify exact user specification:

    If you use 98 out of 100 tokens (remaining = 2) and have 30s out of a minute
    remaining, the request rate cannot be higher than 1 every 15 seconds (delay = 15.0s).
    """
    delay = calculate_request_delay(time_until_reset=30.0, remaining=2, limit=100)
    assert delay == 15.0
    # Request rate is 1 / 15.0 = 0.0667 req/s
    rate = 1.0 / delay
    assert rate == pytest.approx(1.0 / 15.0)


def test_calculate_request_delay_zero_rate_when_exhausted() -> None:
    """Verify rate is zero when threshold is exceeded (remaining == 0) until reset."""
    # 0 tokens remaining with 30s until reset -> delay must be full 30s (rate = 0)
    assert calculate_request_delay(time_until_reset=30.0, remaining=0) == 30.0
    # Negative tokens must raise ValueError
    with pytest.raises(ValueError, match="remaining requests must be non-negative"):
        calculate_request_delay(time_until_reset=45.0, remaining=-5)


def test_calculate_request_delay_variations() -> None:
    """Verify calculate_request_delay across multiple valid quota states."""
    delays = (
        calculate_request_delay(time_until_reset=3000.0, remaining=1000),
        round(calculate_request_delay(time_until_reset=3600.0, remaining=5000), 2),
        round(calculate_request_delay(time_until_reset=2400.0, remaining=2000), 2),
        calculate_request_delay(time_until_reset=0.0, remaining=10),
        calculate_request_delay(time_until_reset=0.0, remaining=0),
    )
    assert delays == (3.0, 0.72, 1.2, 0.0, 0.0)

    # Negative time_until_reset must raise ValueError
    with pytest.raises(ValueError, match="time_until_reset must be non-negative"):
        calculate_request_delay(time_until_reset=-10.0, remaining=10)


def test_quota_state_rejects_negative_values() -> None:
    """Verify QuotaState raises ValueError on negative limit, remaining, used, or reset_epoch."""

    with pytest.raises(ValueError, match="remaining requests must be non-negative"):
        QuotaState(remaining=-1)
    with pytest.raises(ValueError, match="rate limit must be non-negative"):
        QuotaState(limit=-100)
    with pytest.raises(ValueError, match="used requests must be non-negative"):
        QuotaState(used=-5)
    with pytest.raises(ValueError, match="reset_epoch must be non-negative"):
        QuotaState(reset_epoch=-1.0)

    state = QuotaState(remaining=10, limit=100, used=0, reset_epoch=100.0)
    with pytest.raises(ValueError, match="remaining requests must be non-negative"):
        state.remaining = -2
    with pytest.raises(ValueError, match="rate limit must be non-negative"):
        state.limit = -1
    with pytest.raises(ValueError, match="used requests must be non-negative"):
        state.used = -1
    with pytest.raises(ValueError, match="reset_epoch must be non-negative"):
        state.reset_epoch = -5.0
    with pytest.raises(ValueError, match="utilization cost must be non-negative"):
        state.record_utilization(cost=-1)


def test_calculate_request_delay_negative_limit() -> None:
    """Verify calculate_request_delay raises ValueError on negative limit."""
    with pytest.raises(ValueError, match="rate limit must be non-negative"):
        calculate_request_delay(time_until_reset=100.0, remaining=50, limit=-10)


def test_calculate_request_delay_zero_bypass_forbidden() -> None:
    """Verify pacing delay is strictly applied even when 0 tokens have been used (no 0.0s bypass)."""
    # 5000 remaining of 5000 limit with 3600s left -> 3600 / 5000 = 0.72s delay
    delay = calculate_request_delay(time_until_reset=3600.0, remaining=5000, limit=5000)
    assert round(delay, 2) == 0.72


def test_graphql_mandatory_pacing_default_no_bypass() -> None:
    """Verify GitHubRateLimiter applies mandatory pacing without 0.0s threshold bypass."""
    limiter = GitHubRateLimiter()
    now = time.time()

    # 5000 requests in 60 minutes -> 0.72s
    limiter._quotas["graphql"] = QuotaState(remaining=5000, limit=5000, reset_epoch=now + 3600.0)
    delay_5000 = limiter.calculate_delay("graphql")

    # 2000 requests in 40 minutes -> 1.20s
    limiter._quotas["graphql"] = QuotaState(remaining=2000, limit=5000, reset_epoch=now + 2400.0)
    delay_2000 = limiter.calculate_delay("graphql")

    assert (round(delay_5000, 2), round(delay_2000, 2)) == (0.72, 1.2)


def test_rate_limiter_no_initial_quotas(process_fake: ProcessFake) -> None:
    """Verify rate limiter has no hardcoded initial quotas, and that a failed refresh leaves the
    quota unread."""
    limiter = GitHubRateLimiter()
    state = limiter.get_quota("core")
    assert (state.remaining, state.limit, state.reset_epoch) == (None, None, None)

    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(returncode=1, stderr="API unavailable"),
    )
    with pytest.raises(GitHubUnreadError) as raised:
        limiter.calculate_delay("core")
    assert raised.value.error_code == "GITHUB_UNREAD"


def test_rate_limiter_mandatory_pause_enforcement(clock: ClockFake) -> None:
    """Verify acquire institutes a mandatory pause using the calculated delay."""
    limiter = GitHubRateLimiter()
    now = time.time()

    # User scenario: 98 out of 100 tokens used (remaining = 2), 30s until reset
    limiter.update_quota("graphql", remaining=2, limit=100, reset_epoch=now + 30.0)

    delay = limiter.acquire("graphql")
    assert 14.0 <= delay <= 15.5  # ~15.0s
    assert len(clock.waits) == 1
    assert clock.waits[0] == pytest.approx(15.0, abs=0.5)


def test_rate_limiter_mandatory_pause_when_quota_exhausted(clock: ClockFake) -> None:
    """Verify acquire pauses for the full duration until reset when remaining <= 0."""
    limiter = GitHubRateLimiter()
    now = time.time()

    # 0 tokens remaining with 20s until reset
    limiter.update_quota("core", remaining=0, limit=5000, reset_epoch=now + 20.0)

    delay = limiter.acquire("core")
    assert 19.0 <= delay <= 20.0
    assert len(clock.waits) == 1
    assert clock.waits[0] == pytest.approx(20.0, abs=0.5)


def test_a_mandatory_pause_logs_one_debug_record_and_no_info_record(
    caplog: pytest.LogCaptureFixture, clock: ClockFake
) -> None:
    """A pause is per-request detail: one DEBUG record names it, and no record of it is at INFO."""
    caplog.set_level(logging.DEBUG, logger="devops_cli.github.rate_limiter")
    limiter = GitHubRateLimiter()
    limiter.update_quota("core", remaining=0, limit=5000, reset_epoch=time.time() + 20.0)

    limiter.acquire("core")

    pause_levels = [r.levelno for r in caplog.records if "Mandatory pause" in r.getMessage()]
    assert (len(clock.waits), pause_levels) == (1, [logging.DEBUG])


def test_rate_limiter_acquire_mandatory_pacing(tmp_path: Path, clock: ClockFake) -> None:
    """Verify acquire always applies calculated pacing delay with zero threshold bypass."""
    cache_file = tmp_path / "gh_quota.json"
    limiter = GitHubRateLimiter(persist_path=cache_file)
    now = time.time()
    limiter.update_quota("core", remaining=3600, limit=5000, reset_epoch=now + 3600.0)
    delay = limiter.acquire("core")
    assert delay == pytest.approx(1.0, abs=0.1)
    assert len(clock.waits) == 1
    assert clock.waits[0] == pytest.approx(1.0, abs=0.1)


def test_rate_limiter_decrement_quota_estimate(tmp_path: Path) -> None:
    """Verify decrement_quota_estimate decreases remaining tokens and increases delay."""
    cache_file = tmp_path / "gh_quota.json"
    limiter = GitHubRateLimiter(persist_path=cache_file)
    now = time.time()
    limiter.update_quota("core", remaining=10, limit=100, reset_epoch=now + 60.0)

    # With 10 remaining, delay is 60 / 10 = ~6.0s
    assert limiter.calculate_delay("core") == pytest.approx(6.0, abs=0.5)

    # Decrement by 5
    limiter.decrement_quota_estimate("core", cost=5)
    q = limiter.get_quota("core")
    assert q.remaining == 5
    # With 5 remaining, delay is 60 / 5 = ~12.0s
    assert limiter.calculate_delay("core") == pytest.approx(12.0, abs=0.5)


def test_rate_limiter_disk_quota_persistence(tmp_path: Path) -> None:
    """Verify quota state is safely persisted and restored from disk cache."""
    cache_file = tmp_path / "gh_quota.json"
    limiter1 = GitHubRateLimiter(persist_path=cache_file)
    now = time.time()
    limiter1.update_quota("graphql", remaining=2200, limit=5000, reset_epoch=now + 1800.0)
    assert cache_file.is_file()

    # Second limiter loads existing state from disk
    limiter2 = GitHubRateLimiter(persist_path=cache_file)
    q = limiter2.get_quota("graphql")
    assert q.remaining == 2200
    assert q.limit == 5000
    assert q.reset_epoch == pytest.approx(now + 1800.0, abs=1.0)


def test_rate_limiter_backoff_calculation() -> None:
    """Verify backoff calculation on secondary rate limits."""
    limiter = GitHubRateLimiter()
    err_secondary = "GraphQL: API rate limit already exceeded for user ID 7726889."
    assert limiter.is_rate_limit_error(err_secondary) is True

    delay_1 = limiter.retry_delay(None, attempt=1)
    delay_2 = limiter.retry_delay(None, attempt=2)
    non_rate_err = "Error: repository not found"
    assert (
        60.0 <= delay_1 <= 61.0,
        60.0 <= delay_2 <= 62.0,
        limiter.is_rate_limit_error(non_rate_err),
    ) == (True, True, False)


def test_detect_resource_helper() -> None:
    """Verify _detect_resource accurately identifies graphql vs core endpoints."""
    from devops_cli.github.rate_limiter import detect_resource

    assert detect_resource(["api", "graphql", "-f", "query=..."]) == "graphql"
    assert detect_resource(["project", "list", "--owner", "@me"]) == "graphql"
    assert detect_resource(["project", "item-add", "1", "--url", "http://example.com"]) == "graphql"
    assert detect_resource(["api", "user", "-i"]) == "core"
    assert detect_resource(["issue", "list"]) == "graphql"
    assert detect_resource(["pr", "checks", "123"]) == "graphql"
    assert detect_resource(["search", "code", "foo"]) == "code_search"
    assert detect_resource(["search", "issues", "bar"]) == "search"
    assert (
        detect_resource(["api", "repos/owner/repo/code-scanning/alerts/1/autofix"])
        == "code_scanning_autofix"
    )


def test_gh_request_resource_classifies_porcelain_graphql_commands() -> None:
    """GraphQL-backed porcelain commands return graphql."""
    from devops_cli.github.rate_limiter import gh_request_resource

    assert gh_request_resource(["pr", "checks", "1"]) == "graphql"
    assert gh_request_resource(["pr", "list"]) == "graphql"
    assert gh_request_resource(["issue", "list"]) == "graphql"
    assert gh_request_resource(["release", "list"]) == "graphql"
    assert gh_request_resource(["issue", "create"]) == "graphql"
    assert gh_request_resource(["pr", "view", "1"]) == "graphql"
    assert gh_request_resource(["pr", "edit", "1"]) == "graphql"
    assert gh_request_resource(["pr", "ready", "1"]) == "graphql"
    assert gh_request_resource(["pr", "close", "1"]) == "graphql"
    assert gh_request_resource(["project", "list"]) == "graphql"
    assert gh_request_resource(["project", "item-add", "1"]) == "graphql"
    assert gh_request_resource(["issue", "edit", "5"]) == "graphql"
    assert gh_request_resource(["issue", "close", "5"]) == "graphql"
    assert gh_request_resource(["issue", "reopen", "5"]) == "graphql"
    assert gh_request_resource(["issue", "transfer", "42", "owner/dest"]) == "graphql"
    assert gh_request_resource(["status"]) == "graphql"
    assert gh_request_resource(["label", "list"]) == "core"
    assert gh_request_resource(["secret", "list"]) == "core"


def test_gh_request_resource_classifies_rest_endpoints_without_substring_false_positives() -> None:
    """REST endpoints with graphql or search in repo, branch or path return core."""
    from devops_cli.github.rate_limiter import gh_request_resource

    assert gh_request_resource(["api", "repos/graphql/graphql-js/issues"]) == "core"
    assert gh_request_resource(["api", "repos/octo/research/issues"]) == "core"
    assert gh_request_resource(["api", "repos/octo/app/contents/docs/search/index.md"]) == "core"
    assert (
        gh_request_resource(
            [
                "api",
                "-X",
                "POST",
                "repos/o/r/issues/1/comments",
                "-f",
                "body=see search/issues for details",
            ]
        )
        == "core"
    )
    assert gh_request_resource(["api", "repos/o/r/contents/docs/graphql.md"]) == "core"
    assert gh_request_resource(["issue", "lock", "5", "--reason", "Fix GraphQL quota"]) == "core"
    assert gh_request_resource(["api", "graphql", "-f", "query=x"]) == "graphql"
    assert gh_request_resource(["api", "search/issues"]) == "search"
    assert gh_request_resource(["api", "search/code"]) == "code_search"
    assert gh_request_resource(["search", "issues", "x"]) == "search"
    assert gh_request_resource(["search", "code", "x"]) == "code_search"


def test_planned_gh_labels_graphql_porcelain_commands() -> None:
    """planned_gh matches GraphQL read and write labels for porcelain commands."""
    from devops_cli.roadmap.request_plan import planned_gh

    assert planned_gh(["pr", "checks", "1"], "target").method == "GraphQL read"
    assert planned_gh(["pr", "view", "1"], "target").method == "GraphQL read"
    assert planned_gh(["pr", "edit", "1"], "target").method == "GraphQL write"
    assert planned_gh(["pr", "ready", "1"], "target").method == "GraphQL write"
    assert planned_gh(["pr", "close", "1"], "target").method == "GraphQL write"
    assert planned_gh(["issue", "list"], "target").method == "GraphQL read"
    assert planned_gh(["issue", "create"], "target").method == "GraphQL write"
    assert planned_gh(["release", "list"], "target").method == "GraphQL read"


def test_run_gh_normalizes_leading_gh_arg(process_fake: ProcessFake) -> None:
    """Verify run_gh strips leading gh executable if passed redundantly in args."""
    process_fake.answer(
        ["gh", "api", "user"],
        ProcessAnswer(stdout='{"login": "testuser"}'),
    )
    res = run_gh(["gh", "api", "user"])
    assert res.returncode == 0
    assert process_fake.calls[0].argv == ("gh", "api", "user")


def test_run_gh_passively_updates_graphql_quota(process_fake: ProcessFake) -> None:
    """Verify run_gh passively extracts rateLimit field and updates limiter quota."""
    limiter = get_github_rate_limiter()

    process_fake.answer(
        ["gh", "api", "graphql"],
        ProcessAnswer(
            stdout='{"data": {"rateLimit": {"remaining": 3200, "limit": 5000, "resetAt": "2026-09-15T06:00:00Z"}}}'
        ),
    )
    res = run_gh(["api", "graphql", "-f", "query={ viewer { login } }"])
    quota = limiter.get_quota("graphql")
    assert (
        res.returncode,
        quota.remaining,
        quota.limit,
        quota.reset_epoch is not None and quota.reset_epoch > 0,
    ) == (0, 3200, 5000, True)


def test_run_gh_passively_updates_header_quota(process_fake: ProcessFake) -> None:
    """Verify run_gh parses x-ratelimit-* headers from output."""
    limiter = get_github_rate_limiter()

    raw_output = (
        "HTTP/2.0 200 OK\r\n"
        "x-ratelimit-limit: 5000\r\n"
        "x-ratelimit-remaining: 4800\r\n"
        "x-ratelimit-reset: 1773550000\r\n"
        "\r\n"
        '{"id": 123}'
    )
    process_fake.answer(
        ["gh", "api", "users/octocat"],
        ProcessAnswer(stdout=raw_output),
    )
    res = run_gh(["api", "users/octocat", "-i"])
    assert res.returncode == 0
    quota = limiter.get_quota("core")
    assert quota.remaining == 4800
    assert quota.limit == 5000
    assert quota.reset_epoch == 1773550000.0


def test_run_gh_rate_limit_retry(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, process_fake: ProcessFake
) -> None:
    """Verify run_gh retries with backoff on secondary rate limits."""
    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)

    answers = iter(
        [
            ProcessAnswer(
                returncode=1,
                stderr="GraphQL: API rate limit already exceeded for user ID 7726889.",
            ),
            ProcessAnswer(returncode=0, stdout='[{"id": 1}]'),
        ]
    )
    process_fake.answer(
        ["gh", "api", "issues"], ProcessAnswer(side_effect=lambda call: next(answers))
    )
    res = run_gh(["api", "issues"], max_retries=2)
    # Pacing also sleeps on every attempt; the backoff is the wait of at least the secondary floor.
    assert (
        res.returncode,
        res.stdout,
        len(process_fake.calls),
        max(clock.waits) >= limiter.secondary_rate_wait,
    ) == (
        0,
        '[{"id": 1}]',
        2,
        True,
    )


def test_a_gh_retry_after_a_rate_limit_logs_at_info(
    monkeypatch: pytest.MonkeyPatch,
    clock: ClockFake,
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The pause before the retry is an event of the run, not a warning (#8410)."""
    import logging

    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)
    answers = iter(
        [
            ProcessAnswer(returncode=1, stderr="API rate limit already exceeded for user ID 7."),
            ProcessAnswer(returncode=0, stdout="[]"),
        ]
    )
    process_fake.answer(
        ["gh", "api", "issues"], ProcessAnswer(side_effect=lambda call: next(answers))
    )

    with caplog.at_level(logging.DEBUG, logger="devops_cli.github.rate_limiter"):
        run_gh(["api", "issues"], max_retries=2)

    assert [r.levelname for r in caplog.records if "Rate limit encountered" in r.getMessage()] == [
        "INFO"
    ]


def test_run_gh_check_raises_called_process_error(process_fake: ProcessFake) -> None:
    """Verify run_gh raises CalledProcessError when check=True on non-zero exit."""
    process_fake.answer(
        ["gh", "api", "unknown"],
        ProcessAnswer(returncode=4, stderr="Not Found"),
    )
    with pytest.raises(subprocess.CalledProcessError) as exc_info:
        run_gh(["api", "unknown"], check=True, max_retries=0)
    assert exc_info.value.returncode == 4


def test_run_gh_input_passed_to_subprocess(process_fake: ProcessFake) -> None:
    """Verify run_gh passes stdin input to run_subprocess."""
    process_fake.answer(
        ["gh", "api", "graphql"],
        ProcessAnswer(stdout='{"data": {}}'),
    )
    res = run_gh(["api", "graphql"], input='{"query": "viewer"}')
    assert res.returncode == 0
    assert len(process_fake.calls) == 1
    assert process_fake.calls[0].stdin == '{"query": "viewer"}'


@pytest.mark.parametrize(
    ("stdout", "stderr"),
    [
        pytest.param(
            '{"message": "Bad credentials", "status": "401"}',
            "gh: Bad credentials (HTTP 401)",
            id="401-body",
        ),
        pytest.param("<html>upstream</html>", "gh: HTTP 502", id="html-502"),
    ],
)
def test_a_failed_rate_limit_read_returns_its_exit_status_without_reading_its_body(
    stdout: str, stderr: str, process_fake: ProcessFake
) -> None:
    """gh writes GitHub's error body to stdout when `gh api rate_limit` fails: `run_gh` returns
    the failed process for its caller to read, and parses no quota from the body (#983)."""
    before = get_github_rate_limiter().get_quota("core")
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(returncode=1, stdout=stdout, stderr=stderr),
    )
    res = run_gh(["api", "rate_limit"])
    assert (res.returncode, res.stderr, get_github_rate_limiter().get_quota("core")) == (
        1,
        stderr,
        before,
    )


def test_run_gh_rate_limit_endpoint_extracts_all_resources(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """Verify /rate_limit endpoint response updates all resources directly without acquire sleep."""
    limiter = get_github_rate_limiter()
    output = (
        '{"resources": {'
        '"core": {"limit": 5000, "remaining": 4999, "reset": 1773551000},'
        '"graphql": {"limit": 5000, "remaining": 4500, "reset": 1773552000},'
        '"search": {"limit": 30, "remaining": 28, "reset": 1773550060}'
        "}}"
    )

    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(stdout=output),
    )
    res = run_gh(["api", "rate_limit"])
    assert res.returncode == 0
    # rate_limit inspection must not trigger pacing sleep
    assert clock.waits == []

    assert limiter.get_quota("core").remaining == 4999
    assert limiter.get_quota("graphql").remaining == 4500
    assert limiter.get_quota("search").remaining == 28


def test_rate_limit_check_for_another_host_leaves_github_com_quotas_unchanged(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """A rate-limit check that names another host with `--hostname` answers for that host, not
    for github.com, so the github.com quotas stay unchanged (#1968)."""
    limiter = get_github_rate_limiter()
    other_host_output = (
        '{"resources": {'
        '"core": {"limit": 1000, "remaining": 500, "reset": 1773551000},'
        '"graphql": {"limit": 500, "remaining": 400, "reset": 1773552000}'
        "}}"
    )
    before_core = limiter.get_quota("core")
    before_graphql = limiter.get_quota("graphql")
    process_fake.answer(
        ["gh", "api", "rate_limit", "--hostname", "ghe.example.com"],
        ProcessAnswer(stdout=other_host_output),
    )
    res = run_gh(["api", "rate_limit", "--hostname", "ghe.example.com"])
    assert res.returncode == 0
    assert limiter.get_quota("core") == before_core
    assert limiter.get_quota("graphql") == before_graphql


def test_rate_limit_check_for_github_com_updates_quotas(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """A rate-limit check that explicitly names github.com with `--hostname` updates quotas."""
    limiter = get_github_rate_limiter()
    github_output = (
        '{"resources": {"core": {"limit": 5000, "remaining": 4800, "reset": 1773551000}}}'
    )
    process_fake.answer(
        ["gh", "api", "rate_limit", "--hostname", "github.com"],
        ProcessAnswer(stdout=github_output),
    )
    res = run_gh(["api", "rate_limit", "--hostname", "github.com"])
    assert res.returncode == 0
    assert limiter.get_quota("core").remaining == 4800


def test_quota_state_validate_direct() -> None:
    """Verify QuotaState.validate() raises ValueError on negative fields."""
    state = QuotaState()
    state.__dict__["remaining"] = -1
    with pytest.raises(ValueError, match="remaining requests must be non-negative"):
        state.validate()

    state.__dict__["remaining"] = 10
    state.__dict__["limit"] = -1
    with pytest.raises(ValueError, match="rate limit must be non-negative"):
        state.validate()

    state.__dict__["limit"] = 100
    state.__dict__["used"] = -1
    with pytest.raises(ValueError, match="used requests must be non-negative"):
        state.validate()

    state.__dict__["used"] = 0
    state.__dict__["reset_epoch"] = -1.0
    with pytest.raises(ValueError, match="reset_epoch must be non-negative"):
        state.validate()


def test_disk_quota_corrupt_or_unwritable(tmp_path: Path) -> None:
    """Verify disk quota loader handles corrupt JSON and saver handles unwritable directories."""
    from devops_cli.github.rate_limiter import load_disk_quota, save_disk_quota

    corrupt_file = tmp_path / "corrupt.json"
    corrupt_file.write_text("not json content", encoding="utf-8")
    assert load_disk_quota(corrupt_file) == {}

    # Unwritable path handling fails closed with GitHubOperationError naming the path.
    unwritable = Path("/forbidden_sys_dir_test/quota.json")
    with pytest.raises(GitHubOperationError) as write_err:
        save_disk_quota({"core": QuotaState(remaining=10)}, unwritable)
    assert str(unwritable) in str(write_err.value.details)


def test_detect_resource_and_reset_epoch() -> None:
    """Verify _detect_resource and _parse_reset_epoch handle boundary values."""
    from devops_cli.github.rate_limiter import detect_resource, parse_reset_epoch

    assert detect_resource([]) == "core"
    assert detect_resource(["gh"]) == "core"
    assert detect_resource(["api", "repos/owner/repo/dependency-graph/sbom"]) == "dependency_sbom"

    assert (parse_reset_epoch(None), parse_reset_epoch("")) == (None, None)
    with pytest.raises(ValueError, match="Failed to parse resetAt timestamp"):
        parse_reset_epoch("invalid-date-string")
    assert parse_reset_epoch("2026-09-15T12:00:00Z") is not None


def test_parse_safe_helpers() -> None:
    """Verify integer, float parsing and GraphQL extraction safe fallbacks."""
    from devops_cli.github.rate_limiter import (
        _extract_graphql_ratelimit_json,
        _parse_float_safe,
        _parse_int_safe,
    )

    assert _parse_int_safe("not-an-int", 42) == 42
    assert _parse_int_safe(" 10 ", 0) == 10
    assert _parse_float_safe("not-a-float", 3.14) == 3.14
    assert _parse_float_safe(" 2.5 ", 0.0) == 2.5

    limiter = GitHubRateLimiter()
    _extract_graphql_ratelimit_json("not json", limiter)
    _extract_graphql_ratelimit_json('{"data": "not a dict"}', limiter)
    _extract_graphql_ratelimit_json('{"data": {"rateLimit": null}}', limiter)


def test_calculate_delay_remaining_none_or_negative(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify calculate_delay raises error when remaining is None or negative."""
    limiter = GitHubRateLimiter()
    now = time.time()
    state_none = QuotaState(limit=100, reset_epoch=now + 10.0)
    state_none.__dict__["remaining"] = None
    monkeypatch.setattr(limiter, "_resolve_quota_state", lambda _sub: state_none)
    with pytest.raises(GitHubRateLimitError, match="remaining requests is unknown"):
        limiter.calculate_delay("core")

    state_neg = QuotaState(limit=100, reset_epoch=now + 10.0)
    state_neg.__dict__["remaining"] = -5
    monkeypatch.setattr(limiter, "_resolve_quota_state", lambda _sub: state_neg)
    with pytest.raises(ValueError, match="remaining requests must be non-negative"):
        limiter.calculate_delay("core")


def test_update_quota_negative_validations() -> None:
    """Verify update_quota rejects negative parameters."""
    limiter = GitHubRateLimiter()
    with pytest.raises(ValueError, match="remaining requests must be non-negative"):
        limiter.update_quota("core", remaining=-1)
    with pytest.raises(ValueError, match="rate limit must be non-negative"):
        limiter.update_quota("core", remaining=10, limit=-1)
    with pytest.raises(ValueError, match="reset_epoch must be non-negative"):
        limiter.update_quota("core", remaining=10, reset_epoch=-1.0)
    with pytest.raises(ValueError, match="used requests must be non-negative"):
        limiter.update_quota("core", remaining=10, used=-1)


def test_validate_gh_cwd(tmp_path: Path) -> None:
    """Verify _validate_gh_cwd accepts valid directories and rejects non-existent or prohibited system paths."""
    from devops_cli.github.rate_limiter import validate_gh_cwd

    assert validate_gh_cwd(None) is None
    assert validate_gh_cwd(tmp_path) == tmp_path.resolve()

    with pytest.raises(ValueError, match="Invalid cwd directory"):
        validate_gh_cwd(tmp_path / "nonexistent_dir_12345")

    with pytest.raises(ValueError, match="Prohibited system path for cwd"):
        validate_gh_cwd(Path("/etc"))


def test_run_gh_with_cwd_and_called_process_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Verify run_gh passes cwd and raises CalledProcessError when check=True on failure."""
    process_fake.answer(
        ["gh", "pr", "list"],
        ProcessAnswer(stdout="pr list output"),
    )
    res = run_gh(["pr", "list"], cwd=tmp_path)
    assert res.returncode == 0
    assert len(process_fake.calls) == 1
    assert process_fake.calls[0].cwd == tmp_path.resolve()

    # Paginated with check=True and non-zero returncode raises CalledProcessError
    process_fake.answer(
        ["gh", "api", "repos/owner/repo/pulls", "--paginate"],
        ProcessAnswer(returncode=1, stderr="Failed to paginate"),
    )
    with pytest.raises(subprocess.CalledProcessError) as raised:
        run_gh(["api", "repos/owner/repo/pulls", "--paginate"], check=True)
    assert raised.value is not None


def test_quota_state_malformed_types_discarded(tmp_path: Path) -> None:
    """Verify QuotaState.from_dict and _load_disk_quota discard malformed/null fields gracefully."""
    import json

    cache_file = tmp_path / "gh_quota.json"
    cache_file.write_text(
        json.dumps(
            {
                "core": {
                    "limit": None,
                    "remaining": None,
                    "used": None,
                    "reset_epoch": None,
                    "last_updated": None,
                },
                "corrupted": {"used": "not_an_int"},
            }
        ),
        encoding="utf-8",
    )
    from devops_cli.github.rate_limiter import load_disk_quota

    loaded = load_disk_quota(cache_file)
    assert loaded == {}


def test_global_request_tracking_across_limiter_instances(tmp_path: Path) -> None:
    """Verify global requests and quota state synchronize across independent limiter instances."""
    cache_file = tmp_path / "gh_quota.json"
    limiter_a = GitHubRateLimiter(persist_path=cache_file)
    limiter_b = GitHubRateLimiter(persist_path=cache_file)
    now = time.time()
    limiter_a.update_quota("core", remaining=100, limit=100, reset_epoch=now + 100.0)

    limiter_a.acquire("core")
    limiter_b.acquire("core")

    assert (
        limiter_a.get_global_request_count(),
        limiter_b.get_global_request_count(),
        limiter_a.get_quota("core").remaining,
        limiter_b.get_quota("core").remaining,
    ) == (2, 2, 98, 98)


def test_get_quota_live_disk_sync(tmp_path: Path) -> None:
    """Verify get_quota reloads fresh state from disk when updated externally."""
    cache_file = tmp_path / "gh_quota.json"
    limiter_a = GitHubRateLimiter(persist_path=cache_file)
    limiter_b = GitHubRateLimiter(persist_path=cache_file)
    now = time.time()

    limiter_a.update_quota("graphql", remaining=500, limit=5000, reset_epoch=now + 3600.0)
    quota_b = limiter_b.get_quota("graphql")
    assert (quota_b.remaining, quota_b.limit) == (500, 5000)

    # External update from instance A
    limiter_a.update_quota("graphql", remaining=400, limit=5000, reset_epoch=now + 3600.0)
    quota_b_fresh = limiter_b.get_quota("graphql")
    assert quota_b_fresh.remaining == 400


def test_merge_single_quota_preserves_freshest_consumption() -> None:
    """Verify _merge_single_quota never overwrites lower remaining with stale higher count."""
    from devops_cli.github.rate_limiter import merge_single_quota

    disk_state = QuotaState(limit=5000, remaining=3000, used=2000, reset_epoch=1000.0)
    mem_state = QuotaState(limit=5000, remaining=4000, used=1000, reset_epoch=1000.0)

    merged = merge_single_quota(disk_state, mem_state)
    assert (merged.remaining, merged.used) == (3000, 2000)


def test_update_quota_preserves_utilization_on_unknown_used(tmp_path: Path) -> None:
    """Verify update_quota never resets or overwrites tracked used when used is None."""
    limiter = GitHubRateLimiter(persist_path=tmp_path / "gh_quota.json")
    now = time.time()

    limiter.update_quota("graphql", remaining=5000, limit=5000, used=150, reset_epoch=now + 3600.0)
    assert limiter.get_quota("graphql").used == 150

    # Live response without used header must preserve existing utilization, not reset to 0
    limiter.update_quota("graphql", remaining=4900, limit=5000, used=None, reset_epoch=now + 3600.0)
    assert (limiter.get_quota("graphql").used, limiter.get_quota("graphql").remaining) == (
        150,
        4900,
    )


def test_get_quota_unknown_subcommand_does_not_mutate_quotas() -> None:
    """Verify get_quota on untracked subcommand returns blank state without mutating internal quotas."""
    limiter = GitHubRateLimiter()
    quota = limiter.get_quota("nonexistent_subcmd")
    assert (quota.remaining, quota.used, quota.is_valid()) == (None, None, False)
    assert "nonexistent_subcmd" not in limiter._quotas


def test_quota_from_dict_preserves_none_and_rejects_malformed() -> None:
    """Verify QuotaState.from_dict preserves None rather than defaulting to 0, and rejects invalid types."""
    parsed = QuotaState.from_dict({"limit": 5000, "remaining": 5000, "reset_epoch": 1000.0})
    assert (parsed.used, parsed.last_request_epoch) == (None, None)
    with pytest.raises(GitHubRateLimitError, match="Expected dict for QuotaState"):
        QuotaState.from_dict("not_a_dict")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Malformed quota state dictionary"):
        QuotaState.from_dict({"limit": "not_an_int"})
    with pytest.raises(ValueError, match="Malformed quota state dictionary"):
        QuotaState.from_dict({"reset_epoch": -10.0})


def test_backoff_and_quota_max_age_enforcement() -> None:
    """Verify calculate_backoff_delay pauses for full reset epoch and quota_max_age detects stale quota."""
    limiter = GitHubRateLimiter(quota_max_age=10.0)
    now = time.time()
    limiter.update_quota("core", remaining=0, limit=5000, reset_epoch=now + 120.0)
    delay = limiter.retry_delay(None, attempt=1, subcommand="core")
    assert 118.0 <= delay <= 121.0

    state = QuotaState(
        limit=5000,
        remaining=4000,
        reset_epoch=now + 3600.0,
        last_updated=now - 20.0,
    )
    assert not state.is_valid(now=now, max_age=limiter.quota_max_age)
    assert state.is_valid(now=now) is True


def test_rate_limiter_acquire_propagates_unresolvable_quota_error(
    tmp_path: Path, clock: ClockFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify acquire propagates GitHubRateLimitError when quota state cannot be resolved."""
    cache_file = tmp_path / "gh_quota.json"
    limiter = GitHubRateLimiter(persist_path=cache_file, min_interval=0.05)

    def raise_offline(_sub: str) -> QuotaState:
        raise GitHubRateLimitError("offline")

    monkeypatch.setattr(limiter, "_resolve_quota_state", raise_offline)
    with pytest.raises(GitHubRateLimitError, match="offline"):
        limiter.acquire("core")
    assert clock.waits == []


def test_extract_rate_limit_endpoint_response_valid() -> None:
    """Verify _extract_rate_limit_endpoint_response parses valid metrics without defaulting reset to 0.0."""
    from devops_cli.github.rate_limiter import (
        GitHubRateLimiter,
        _extract_rate_limit_endpoint_response,
    )

    limiter = GitHubRateLimiter()
    raw = json.dumps(
        {
            "resources": {
                "core": {"limit": 5000, "remaining": 4900, "used": 100, "reset": 1789249509},
                "search": {"limit": 30, "remaining": 25},
            }
        }
    )
    _extract_rate_limit_endpoint_response(raw, limiter)
    core_quota = limiter.get_quota("core")
    assert (core_quota.remaining, core_quota.limit, core_quota.used, core_quota.reset_epoch) == (
        4900,
        5000,
        100,
        1789249509.0,
    )
    search_quota = limiter.get_quota("search")
    assert (search_quota.remaining, search_quota.limit, search_quota.reset_epoch) == (
        25,
        30,
        None,
    )


def test_extract_rate_limit_endpoint_response_invalid_format_raises() -> None:
    """Verify _extract_rate_limit_endpoint_response raises GitHubRateLimitError on invalid payload format."""
    from devops_cli.exceptions.git import GitHubRateLimitError
    from devops_cli.github.rate_limiter import (
        GitHubRateLimiter,
        _extract_rate_limit_endpoint_response,
    )

    limiter = GitHubRateLimiter()
    with pytest.raises(GitHubRateLimitError) as exc_info:
        _extract_rate_limit_endpoint_response("not-json", limiter)
    assert "Invalid rate_limit payload format" in str(exc_info.value)

    with pytest.raises(GitHubRateLimitError) as exc_info2:
        _extract_rate_limit_endpoint_response('{"no_resources": true}', limiter)
    assert "Missing resources dictionary" in str(exc_info2.value)


def test_extract_rate_limit_endpoint_response_malformed_metric_raises() -> None:
    """Verify _extract_rate_limit_endpoint_response raises GitHubRateLimitError on malformed metric values."""
    from devops_cli.exceptions.git import GitHubRateLimitError
    from devops_cli.github.rate_limiter import (
        GitHubRateLimiter,
        _extract_rate_limit_endpoint_response,
    )

    limiter = GitHubRateLimiter()
    bad_payload = json.dumps({"resources": {"core": {"remaining": "not-an-int"}}})
    with pytest.raises(GitHubRateLimitError) as exc_info:
        _extract_rate_limit_endpoint_response(bad_payload, limiter)
    assert "Malformed rate limit metric" in str(exc_info.value)


def test_server_retry_after_returned_unchanged() -> None:
    """Verify server Retry-After delay is returned unchanged without local cap clamping."""
    limiter = GitHubRateLimiter(secondary_max_cap=300.0)
    assert limiter.retry_delay(450.0, attempt=1) == 450.0


def test_local_cap_bounds_client_growth_on_secondary_rate_limit() -> None:
    """Verify local cap bounds only the client's own growth on secondary rate limits."""
    limiter_default = GitHubRateLimiter()
    limiter_custom = GitHubRateLimiter(secondary_rate_wait=60.0, secondary_max_cap=75.0)
    delay_high_attempt = limiter_default.retry_delay(None, attempt=20)
    delay_custom_cap = limiter_custom.retry_delay(None, attempt=10)
    assert (
        60.0 <= delay_high_attempt <= 300.0,
        60.0 <= delay_custom_cap <= 75.0,
    ) == (True, True)


def test_quota_remaining_positive_does_not_sleep_until_primary_reset() -> None:
    """Verify non-exhausted quota (remaining > 0) does not wait until primary reset epoch."""
    limiter = GitHubRateLimiter()
    now = time.time()
    limiter.update_quota("core", remaining=4999, limit=5000, reset_epoch=now + 3000.0)
    delay = limiter.retry_delay(None, attempt=1, subcommand="core")
    assert (delay < 3000.0, 60.0 <= delay <= 61.0) == (True, True)


def test_max_rate_limit_wait_raises_github_rate_limit_error() -> None:
    """Verify max_rate_limit_wait raises GitHubRateLimitError when required wait exceeds cap."""
    limiter = GitHubRateLimiter(max_rate_limit_wait=50.0)

    with pytest.raises(GitHubRateLimitError, match="exceeds max_rate_limit_wait") as exc_sec:
        limiter.retry_delay(None, attempt=1)

    with pytest.raises(GitHubRateLimitError, match="exceeds max_rate_limit_wait") as exc_retry:
        limiter.retry_delay(90.0, attempt=1)

    now = time.time()
    limiter.update_quota("core", remaining=0, limit=5000, reset_epoch=now + 180.0)
    with pytest.raises(GitHubRateLimitError, match="Required primary rate limit wait") as exc_prim:
        limiter.retry_delay(None, attempt=1, subcommand="core")

    assert (
        "secondary" in str(exc_sec.value).lower(),
        "retry-after" in str(exc_retry.value).lower(),
        "primary" in str(exc_prim.value).lower(),
    ) == (True, True, True)


def test_no_wait_goes_past_the_end_that_a_caller_sets(clock: ClockFake) -> None:
    """A step with 50 s takes a pause and a retry wait that end in that time and refuses each other
    one (#11742). The limiter of another identity has the same end, and the end is over with the
    context. A pause that the limiter refuses takes no slot of the next request."""
    limiter, other = GitHubRateLimiter(), GitHubRateLimiter(max_rate_limit_wait=5.0)
    now = time.time()
    for resource, reset in (("core", 40.0), ("search", 90.0)):
        limiter.update_quota(resource, remaining=0, limit=5000, reset_epoch=now + reset)

    with github_waits_end_by(now + 50.0):
        assert limiter.acquire("core") == pytest.approx(40.0, abs=0.5)
        with pytest.raises(GitHubRateLimitError, match="ends after the time"):
            limiter.acquire("search")
        assert limiter.retry_delay(5.0) == 5.0
        with pytest.raises(GitHubRateLimitError, match=r"wait of 90\.0s exceeds"):
            limiter.retry_delay(90.0)
        with pytest.raises(GitHubRateLimitError, match=r"max_rate_limit_wait of 5\.0s"):
            other.retry_delay(6.0)

    assert limiter.retry_delay(90.0) == 90.0
    assert limiter.acquire("search") <= 90.0
    assert len(clock.waits) == 2


@pytest.mark.parametrize(("outer", "inner"), [(10.0, 900.0), (900.0, 10.0)])
def test_the_earlier_of_two_ends_for_the_waits_holds(
    clock: ClockFake, outer: float, inner: float
) -> None:
    """A step inside another step can make the time shorter, and it cannot make it longer."""
    limiter, now = GitHubRateLimiter(), time.time()

    with github_waits_end_by(now + outer):
        with (
            github_waits_end_by(now + inner),
            pytest.raises(GitHubRateLimitError, match=r"wait of 60\.0s exceeds"),
        ):
            limiter.retry_delay(60.0)
        if outer > inner:
            assert limiter.retry_delay(60.0) == 60.0


def test_rate_limiter_throttle_persistence_across_instances(tmp_path: Path) -> None:
    """Verify throttle counts and backoff sleep duration persist to disk and sync across instances."""
    quota_file = tmp_path / "gh_quota.json"
    limiter1 = GitHubRateLimiter(persist_path=quota_file)
    limiter1.record_throttle(45.5, resource="core")
    limiter1.record_throttle(62.0, resource="graphql")

    limiter2 = GitHubRateLimiter(persist_path=quota_file)
    assert (
        limiter1.get_total_throttles(),
        limiter1.get_total_wait_seconds(),
        limiter2.get_total_throttles(),
        limiter2.get_total_wait_seconds(),
    ) == (2, 107.5, 2, 107.5)


def test_the_rate_limit_check_reads_every_rate_limit_row_of_the_gh_output_table() -> None:
    """A rate limit is what the gh classifier's rate-limit rows call one (#983): the secondary
    rows count. gh project's owner lookup, a refused login, a missing scope and text gh echoes
    from the request, such as a `fix/...-retry-after` branch, do not."""
    limiter = GitHubRateLimiter()
    assert [
        limiter.is_rate_limit_error(said)
        for said in (
            "You have exceeded a secondary rate limit. Please wait a few minutes.",
            "gh: Please retry your request again later. (HTTP 403)",
            "HTTP 403: You have exceeded a secondary rate limit. Please retry after 120 seconds.",
            "API rate limit exceeded for user ID 12345",
            "unknown owner type",
            "gh: Bad credentials (HTTP 401)",
            "error: your authentication token is missing required scopes [read:project]",
            "HTTP 404: Not Found "
            "(https://api.github.com/repos/o/r/actions/runs?branch=fix%2F705-retry-after-handling)",
            "pull request create failed: GraphQL: No commits between main and "
            "fix/705-retry-after-handling (createPullRequest)",
            "repository not found",
            "",
        )
    ] == [True, True, True, True, False, False, False, False, False, False, False]


def test_run_gh_backs_off_on_a_rate_limit_only_a_secondary_row_names(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, process_fake: ProcessFake
) -> None:
    """gh's first answer names a secondary rate limit in words only the secondary rows hold:
    `run_gh` waits at least the secondary floor and sends the command again (#983)."""
    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)
    answers = iter(
        [
            ProcessAnswer(
                returncode=1, stderr="gh: Please retry your request again later. (HTTP 403)"
            ),
            ProcessAnswer(returncode=0, stdout="[]"),
        ]
    )
    process_fake.answer(
        ["gh", "api", "issues"], ProcessAnswer(side_effect=lambda call: next(answers))
    )
    res = run_gh(["api", "issues"], max_retries=2)
    assert (
        res.returncode,
        len(process_fake.calls),
        max(clock.waits) >= limiter.secondary_rate_wait,
    ) == (
        0,
        2,
        True,
    )


_PARTIAL_GRAPHQL_ANSWER = (
    '{{"data": {{"repository": {{"issues": {{"nodes": [{{"number": 705, "title": "{title}"}}]}}}}}},'
    ' "errors": [{{"type": "FORBIDDEN", "message": "Resource not accessible by integration"}}]}}'
)


@pytest.mark.parametrize(
    "title",
    [
        pytest.param("docs: what to do when the API rate limit exceeded", id="rate-limit-row"),
        pytest.param("unknown owner type", id="owner-lookup-phrase"),
    ],
)
def test_run_gh_backs_off_on_gh_s_stderr_never_on_github_s_answer_on_stdout(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, title: str, process_fake: ProcessFake
) -> None:
    """A failed `gh api graphql` copies GitHub's partial answer, issue titles included, to
    stdout and writes only `gh: <message>` to stderr. A title that reads like a rate limit is
    GitHub's data, not gh's failure: the command is sent once, with no backoff (#983)."""
    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)
    process_fake.answer(
        ["gh", "api", "graphql"],
        ProcessAnswer(
            returncode=1,
            stdout=_PARTIAL_GRAPHQL_ANSWER.format(title=title),
            stderr="gh: Resource not accessible by integration",
        ),
    )
    res = run_gh(["api", "graphql", "-f", "query=query { viewer { login } }"], max_retries=2)
    assert (
        res.returncode,
        len(process_fake.calls),
        max(clock.waits, default=0.0) < limiter.secondary_rate_wait,
    ) == (
        1,
        1,
        True,
    )


def test_each_identity_keeps_its_own_quota(
    monkeypatch: pytest.MonkeyPatch, isolate_data_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Tokens A and B write separate ledgers, never reuse cached answers, and leak no token."""
    tokens = ("gho_identityAAAA", "gho_identityBBBB")
    caplog.set_level(logging.DEBUG, logger="devops_cli.github.rate_limiter")
    limiters: list[GitHubRateLimiter] = []
    answer = subprocess.CompletedProcess([], 0, stdout='[{"number": 1}]', stderr="")
    seen: list[str | None] = []

    def child(*_args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.append(token_seen(kwargs["env"]))
        return answer

    reset_process_runner()
    try:
        with faked_children(side_effect=child):
            for token in tokens:
                monkeypatch.setattr(process, "_github_tokens", {None: (token, None)})
                limiter = get_github_rate_limiter()
                limiter.update_quota(
                    "core", remaining=5000, limit=5000, reset_epoch=time.time() + 60.0
                )
                run_gh(["api", "repos/octo/repo/issues"])
                run_gh(["api", "repos/octo/repo/issues"])
                limiters.append(limiter)
        identity_dirs = [
            limiter.persist_path.parent for limiter in limiters if limiter.persist_path
        ]
        written = [str(path) for path in isolate_data_dir.rglob("*")]
        assert (
            seen,
            [directory.name for directory in identity_dirs],
            [(directory / "responses").exists() for directory in identity_dirs],
            [(directory / "gh_quota.json").is_file() for directory in identity_dirs],
            [token for token in tokens if token in "\n".join(written) or token in caplog.text],
        ) == (
            [tokens[0], tokens[0], tokens[1], tokens[1]],
            [hashlib.sha256(token.encode()).hexdigest()[:16] for token in tokens],
            [False, False],
            [True, True],
            [],
        )
    finally:
        set_process_runner(ProcessFake())


# ── Write pacing decided from the request gh sends (#1125) ────────────────────

_MUTATION = (
    "mutation ResolveThread($id: ID!) { resolveReviewThread(input: {threadId: $id}) "
    "{ thread { id } } }"
)
_QUERY = "query Viewer { viewer { login } }"
_TWO_OPERATIONS = f"{_QUERY}\n{_MUTATION}"
_AFTER_A_COMMENT = f"# resolve the thread the reviewer answered\n{_MUTATION}"
_AFTER_A_FRAGMENT = (
    "fragment ThreadId on PullRequestReviewThread { id }\n"
    "mutation ResolveThread($id: ID!) { resolveReviewThread(input: {threadId: $id}) "
    "{ thread { ...ThreadId } } }"
)


def _paced_as_write(args: list[str], *, input: str | None = None, cwd: Path | None = None) -> bool:
    """Run `args` through `run_gh` with gh stubbed; the `is_mutation` its one acquire got."""
    fake = cast(ProcessFake, get_process_runner())
    fake.answer(lambda _: True, ProcessAnswer(stdout="{}"))
    limiter = get_github_rate_limiter()
    original_acquire = limiter.acquire
    recorded_is_mutation: list[bool] = []

    def spy_acquire(resource: str = "core", is_mutation: bool = False, **kwargs: Any) -> float:
        recorded_is_mutation.append(is_mutation)
        return 0.0

    setattr(limiter, "acquire", spy_acquire)
    try:
        run_gh(args, input=input, cwd=cwd)
    finally:
        setattr(limiter, "acquire", original_acquire)
    (is_mutation,) = recorded_is_mutation
    return bool(is_mutation)


_API_REQUESTS: list[tuple[str, list[str], str | None, dict[str, str], bool]] = [
    # The issue's table, with the corrected answers.
    ("graphql-mutation-in-a-field", ["api", "graphql", "-f", f"query={_MUTATION}"], None, {}, True),
    (
        "graphql-mutation-on-stdin",
        ["api", "graphql", "--input", "-"],
        json.dumps({"query": _MUTATION, "variables": {"id": "T1"}}),
        {},
        True,
    ),
    (
        "rest-fields-post",
        ["api", "repos/o/r/pulls", "-f", "title=t", "-f", "head=h"],
        None,
        {},
        True,
    ),
    (
        "rest-input-file-posts",
        ["api", "repos/o/r/rulesets", "--input", "file.json"],
        None,
        {"file.json": "{}"},
        True,
    ),
    (
        "rest-explicit-post",
        ["api", "-X", "POST", "repos/o/r/issues", "-f", "title=t"],
        None,
        {},
        True,
    ),
    # The document's operation decides a GraphQL request.
    (
        "mutation-after-a-comment",
        ["api", "graphql", "-f", f"query={_AFTER_A_COMMENT}"],
        None,
        {},
        True,
    ),
    (
        "mutation-after-a-fragment",
        ["api", "graphql", "-f", f"query={_AFTER_A_FRAGMENT}"],
        None,
        {},
        True,
    ),
    ("shorthand-query", ["api", "graphql", "-f", "query={ viewer { login } }"], None, {}, False),
    ("named-query", ["api", "graphql", "-f", f"query={_QUERY}"], None, {}, False),
    (
        "operation-name-selects-the-query",
        ["api", "graphql", "-f", f"query={_TWO_OPERATIONS}", "-f", "operationName=Viewer"],
        None,
        {},
        False,
    ),
    (
        "operation-name-selects-the-mutation",
        ["api", "graphql", "-f", f"query={_TWO_OPERATIONS}", "-F", "operationName=ResolveThread"],
        None,
        {},
        True,
    ),
    (
        "body-operation-name-selects-the-query",
        ["api", "graphql", "--input", "-"],
        json.dumps({"query": _TWO_OPERATIONS, "operationName": "Viewer"}),
        {},
        False,
    ),
    (
        "two-operations-and-no-name",
        ["api", "graphql", "-f", f"query={_TWO_OPERATIONS}"],
        None,
        {},
        True,
    ),
    (
        "typed-field-reads-a-mutation-file",
        ["api", "graphql", "-F", "query=@op.graphql"],
        None,
        {"op.graphql": _MUTATION},
        True,
    ),
    (
        "typed-field-reads-a-query-file",
        ["api", "graphql", "-F", "query=@op.graphql"],
        None,
        {"op.graphql": _QUERY},
        False,
    ),
    ("typed-field-reads-stdin", ["api", "graphql", "-F", "query=@-"], _QUERY, {}, False),
    (
        "raw-field-sends-the-literal-not-the-file",
        ["api", "graphql", "-f", "query=@op.graphql"],
        None,
        {"op.graphql": _QUERY},
        True,
    ),
    (
        "input-file-holds-a-query",
        ["api", "graphql", "--input", "body.json"],
        None,
        {"body.json": json.dumps({"query": _QUERY})},
        False,
    ),
    # Every way gh accepts a method, and its default.
    (
        "method-get-with-a-field",
        ["api", "--method", "GET", "search/issues", "-f", "q=x"],
        None,
        {},
        False,
    ),
    ("attached-get", ["api", "-XGET", "search/issues", "-f", "q=x"], None, {}, False),
    (
        "accept-header-and-no-field",
        ["api", "-H", "Accept: application/vnd.github.raw+json", "repos/o/r/readme"],
        None,
        {},
        False,
    ),
    ("plain-get", ["api", "repos/o/r/pulls"], None, {}, False),
    ("attached-post", ["api", "-XPOST", "repos/o/r/pages/builds"], None, {}, True),
    ("equals-post", ["api", "-X=POST", "repos/o/r/pages/builds"], None, {}, True),
    ("long-equals-patch", ["api", "--method=PATCH", "repos/o/r/milestones/1"], None, {}, True),
    ("lower-case-delete", ["api", "--method", "delete", "repos/o/r/milestones/1"], None, {}, True),
    ("combined-include-and-put", ["api", "-iXPUT", "repos/o/r/pulls/1/merge"], None, {}, True),
    ("attached-raw-field", ["api", "repos/o/r/issues", "-ftitle=t"], None, {}, True),
    ("long-typed-field", ["api", "repos/o/r/pulls", "--field=draft=true"], None, {}, True),
    # `--paginate` doesn't make a write a read.
    (
        "paginated-rest-fields-post",
        ["api", "repos/o/r/issues", "--paginate", "-f", "title=t"],
        None,
        {},
        True,
    ),
    (
        "paginated-graphql-mutation",
        ["api", "graphql", "--paginate", "-f", "query=mutation { x }"],
        None,
        {},
        True,
    ),
    (
        "paginated-graphql-query",
        [
            "api",
            "graphql",
            "--paginate",
            "-f",
            "query=query($endCursor: String) { viewer { login } }",
        ],
        None,
        {},
        False,
    ),
    # Whatever cannot be read counts as a write.
    ("document-does-not-parse", ["api", "graphql", "-f", "query=query { viewer {"], None, {}, True),
    ("paginated-graphql-without-a-document", ["api", "graphql", "--paginate"], None, {}, True),
    (
        "paginated-graphql-query-on-unseen-stdin",
        ["api", "graphql", "--paginate", "-F", "query=@-"],
        None,
        {},
        True,
    ),
    (
        "paginated-graphql-body-on-unseen-stdin",
        ["api", "graphql", "--paginate", "--input", "-"],
        None,
        {},
        True,
    ),
    (
        "paginated-graphql-unreadable-file",
        ["api", "graphql", "--paginate", "-F", "query=@missing.graphql"],
        None,
        {},
        True,
    ),
    ("input-body-is-not-json", ["api", "graphql", "--input", "-"], _QUERY, {}, True),
    ("unreadable-file", ["api", "graphql", "-F", "query=@missing.graphql"], None, {}, True),
    ("argv-does-not-parse", ["api", "repos/o/r/pulls", "-X"], None, {}, True),
    ("graphql-without-a-document", ["api", "graphql"], None, {}, True),
    # Known limit: forms gh's flag parser accepts and argparse doesn't, so they count as writes.
    ("switch-given-a-value", ["api", "repos/o/r/pulls", "--paginate=true"], None, {}, True),
    ("dash-leading-value", ["api", "repos/o/r/pulls", "--jq", "-.a"], None, {}, True),
]


@pytest.mark.parametrize(
    ("args", "stdin", "files", "write"),
    [case[1:] for case in _API_REQUESTS],
    ids=[case[0] for case in _API_REQUESTS],
)
def test_gh_api_is_paced_as_a_write_from_the_request_gh_sends(
    tmp_path: Path, args: list[str], stdin: str | None, files: dict[str, str], write: bool
) -> None:
    """A `gh api` request is a write when gh sends POST, PUT, PATCH or DELETE, or, for
    `graphql`, when the operation it runs is a mutation. Relative `@file` and `--input` paths
    resolve against `run_gh`'s cwd, and stdin is `run_gh`'s input."""
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert _paced_as_write(args, input=stdin, cwd=tmp_path) is write


_HIGH_LEVEL_READS = [
    ["issue", "list", "--label", "sync"],
    ["label", "list", "--json", "name"],
    ["pr", "checks", "5"],
    ["pr", "diff", "5", "--color", "never"],
    ["pr", "list", "--state", "open"],
    ["pr", "view", "5", "--json", "title"],
    ["project", "field-list", "2", "--owner", "o"],
    ["project", "item-list", "2", "--owner", "o", "--format", "json"],
    ["project", "list", "--owner", "@me"],
    ["release", "list"],
    ["release", "view", "v0.2.26"],
    ["repo", "view", "o/r"],
    ["run", "list", "--branch", "main"],
    ["run", "view", "1"],
    ["search", "issues", "create", "--repo", "o/r"],
    # gh takes `-R`/`--repo` and `--owner` before the verb too.
    ["-R", "o/r", "issue", "list"],
    ["issue", "-R", "o/r", "list"],
    ["pr", "--repo", "o/r", "view", "1"],
    ["--repo", "o/r", "pr", "view", "1"],
    ["project", "--owner", "o", "item-list", "2"],
]
_HIGH_LEVEL_WRITES = [
    ["issue", "close", "5"],
    ["issue", "create", "--title", "t", "--body", "b"],
    ["label", "create", "sync"],
    ["pr", "close", "5"],
    ["pr", "create", "--title", "list"],
    ["pr", "edit", "5", "--add-label", "x"],
    ["pr", "ready", "5"],
    ["project", "create", "--owner", "o", "--title", "Roadmap"],
    ["project", "field-create", "2", "--owner", "o", "--name", "Value"],
    ["project", "field-delete", "--id", "F1"],
    ["project", "item-add", "2", "--owner", "o", "--url", "https://github.com/o/r/issues/1"],
    ["project", "item-create", "2", "--owner", "o", "--title", "t"],
    ["project", "item-delete", "2", "--owner", "o", "--id", "I1"],
    ["project", "item-edit", "--id", "I1", "--project-id", "P1", "--text", "view"],
    ["project", "link", "3", "--owner", "o", "--repo", "o/r"],
    ["release", "edit", "v0.2.26", "--draft=false"],
]


@pytest.mark.parametrize(
    ("args", "write"),
    [(args, False) for args in _HIGH_LEVEL_READS] + [(args, True) for args in _HIGH_LEVEL_WRITES],
    ids=[" ".join(args) for args in _HIGH_LEVEL_READS + _HIGH_LEVEL_WRITES],
)
def test_a_high_level_gh_command_is_classified_by_the_verb_in_the_verb_position(
    args: list[str], write: bool
) -> None:
    """A read verb in the verb position, or the `search` group, is a read; any other verb is a
    write, whatever words its options carry."""
    assert _paced_as_write(args) is write


def test_a_paginated_write_is_sent_once_as_given_and_paced_as_a_write(
    process_fake: ProcessFake,
) -> None:
    """`run_gh` hands gh a `--paginate` request as given, so a write with `--paginate` goes to
    gh once, unchanged, after one write acquire."""
    args = ["api", "repos/o/r/issues", "--paginate", "-f", "title=t"]
    process_fake.answer(["gh", *args], ProcessAnswer(stdout="{}"))
    limiter = get_github_rate_limiter()
    original_acquire = limiter.acquire
    recorded_is_mutation: list[bool] = []

    def spy_acquire(resource: str = "core", is_mutation: bool = False, **kwargs: Any) -> float:
        recorded_is_mutation.append(is_mutation)
        return 0.0

    setattr(limiter, "acquire", spy_acquire)
    try:
        run_gh(args)
    finally:
        setattr(limiter, "acquire", original_acquire)

    assert (
        [list(call.argv) for call in process_fake.calls],
        recorded_is_mutation,
    ) == (
        [["gh", *args]],
        [True],
    )


def test_gh_auth_is_not_paced(process_fake: ProcessFake) -> None:
    """`gh auth` runs outside the ledger, so it acquires nothing."""
    process_fake.answer(["gh", "auth", "status"], ProcessAnswer())
    limiter = get_github_rate_limiter()
    original_acquire = limiter.acquire
    acquire_calls: list[Any] = []

    def spy_acquire(*args: Any, **kwargs: Any) -> float:
        acquire_calls.append((args, kwargs))
        return 0.0

    setattr(limiter, "acquire", spy_acquire)
    try:
        run_gh(["auth", "status"])
    finally:
        setattr(limiter, "acquire", original_acquire)

    assert len(acquire_calls) == 0


def test_the_classifier_takes_a_request_description() -> None:
    """The classifier reads a request description, so a caller that builds its own request
    (#983's session) asks the same question `run_gh`'s argv parser does."""
    from devops_cli.github.request_classifier import GitHubRequest, is_write_request

    requests = [
        GitHubRequest(method="GET", endpoint="repos/o/r/pulls"),
        GitHubRequest(method="post", endpoint="repos/o/r/issues"),
        GitHubRequest(method="DELETE", endpoint="repos/o/r/milestones/1"),
        GitHubRequest(method="POST", endpoint="graphql", document=_QUERY),
        GitHubRequest(method="POST", endpoint="graphql", document=_MUTATION),
        GitHubRequest(
            method="POST", endpoint="graphql", document=_TWO_OPERATIONS, operation_name="Viewer"
        ),
        GitHubRequest(method="POST", endpoint="graphql", document=_TWO_OPERATIONS),
        GitHubRequest(method="POST", endpoint="graphql"),
    ]
    assert [is_write_request(request) for request in requests] == [
        False,
        True,
        True,
        False,
        True,
        False,
        True,
        True,
    ]


def test_graphql_core_is_imported_only_to_classify_a_graphql_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No module imports graphql-core at load time, and only a `graphql` request needs it:
    with its import blocked, REST requests and high-level commands are still classified."""
    import ast
    import sys

    import devops_cli.github.rate_limiter as rate_limiter_module
    import devops_cli.github.request_classifier as classifier_module
    from devops_cli.github.request_classifier import is_write_gh_command

    def top_level_imports(path: str) -> set[str]:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        names = {a.name for n in tree.body if isinstance(n, ast.Import) for a in n.names}
        return names | {n.module or "" for n in tree.body if isinstance(n, ast.ImportFrom)}

    loaded = top_level_imports(str(rate_limiter_module.__file__)) | top_level_imports(
        str(classifier_module.__file__)
    )
    monkeypatch.setitem(sys.modules, "graphql", None)
    answers = [
        is_write_gh_command(["api", "repos/o/r/pulls"]),
        is_write_gh_command(["api", "-X", "POST", "repos/o/r/issues"]),
        is_write_gh_command(["issue", "list"]),
    ]
    with pytest.raises(ImportError) as raised:
        is_write_gh_command(["api", "graphql", "-f", f"query={_QUERY}"])
    assert raised.value is not None
    assert ([name for name in loaded if name.split(".")[0] == "graphql"], answers) == (
        [],
        [False, True, False],
    )


def test_the_write_interval_holds_across_resources(clock: ClockFake) -> None:
    """A REST write and a GraphQL write acquired at the same instant are scheduled at least
    `mutation_min_interval` apart; a GraphQL query at that instant is paced by its quota."""
    now = 1_000_000.0
    clock.move_to(now)

    def limiter() -> GitHubRateLimiter:
        fresh = GitHubRateLimiter(mutation_min_interval=1.0)
        for resource in ("core", "graphql"):
            fresh.update_quota(resource, remaining=5000, limit=5000, reset_epoch=now + 3600.0)
        return fresh

    writes = limiter()
    rest_write = writes.acquire("core", is_mutation=True)
    clock.move_to(now)
    graphql_write = writes.acquire("graphql", is_mutation=True)
    clock.move_to(now)
    reads = limiter()
    reads.acquire("core", is_mutation=True)
    clock.move_to(now)
    graphql_read = reads.acquire("graphql")
    assert (rest_write, graphql_write, graphql_read, len(clock.waits)) == (
        1.0,
        2.0,
        pytest.approx(0.72),
        4,
    )


def _write_pacing_limiter(now: float, *, core_remaining: int = 5000) -> GitHubRateLimiter:
    """A limiter with a one-second write interval and both quotas resetting in an hour."""
    limiter = GitHubRateLimiter(mutation_min_interval=1.0)
    limiter.update_quota("core", remaining=core_remaining, limit=5000, reset_epoch=now + 3600.0)
    limiter.update_quota("graphql", remaining=5000, limit=5000, reset_epoch=now + 3600.0)
    return limiter


def test_a_write_pushed_by_another_resource_does_not_delay_reads_after_it(
    clock: ClockFake,
) -> None:
    """A core write pushed to 2.0 s by a GraphQL write leaves core's own schedule at its
    quota's pace, so a core read after it waits 1.0 s plus core's pace (about 0.72 s), as it
    would with no GraphQL write."""
    now = 1_000_000.0
    clock.move_to(now)
    limiter = _write_pacing_limiter(now)
    sleeps = []
    for resource, is_mutation in (("graphql", True), ("core", True), ("core", False)):
        clock.move_to(now)
        sleeps.append(limiter.acquire(resource, is_mutation=is_mutation))
    assert sleeps == [1.0, 2.0, pytest.approx(1.72, abs=0.01)]


def test_a_write_waits_its_interval_through_the_clock_seam(
    clock: ClockFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A write waits its one-second interval through the clock seam, which `ClockFake` answers,
    and never through the stdlib `time.sleep` (#4666)."""
    now = 1_000_000.0
    clock.move_to(now)
    limiter = _write_pacing_limiter(now)

    def refuse_stdlib_sleep(seconds: float) -> None:
        raise AssertionError(f"the rate limiter waited {seconds} s through time.sleep")

    monkeypatch.setattr(time, "sleep", refuse_stdlib_sleep)
    waited = limiter.acquire("core", is_mutation=True)
    assert (waited, clock.waits) == (1.0, [1.0])


def test_a_retry_waits_its_backoff_through_the_clock_seam(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, process_fake: ProcessFake
) -> None:
    """After a secondary rate limit, `run_gh` waits its backoff through the clock seam, which
    `ClockFake` answers, and never through the stdlib `time.sleep` (#4666)."""
    limiter = get_github_rate_limiter()
    stdlib_waits: list[float] = []
    monkeypatch.setattr(time, "sleep", stdlib_waits.append)
    answers = iter(
        [
            ProcessAnswer(returncode=1, stderr="You have exceeded a secondary rate limit."),
            ProcessAnswer(stdout="[]"),
        ]
    )
    process_fake.answer(
        ["gh", "api", "issues"], ProcessAnswer(side_effect=lambda call: next(answers))
    )
    result = run_gh(["api", "issues"], max_retries=2)
    backoff = [wait for wait in clock.waits if wait >= limiter.secondary_rate_wait]
    assert (result.returncode, stdlib_waits, len(backoff)) == (0, [], 1)


def test_the_writes_of_a_command_test_over_gh_edge_wait_through_the_clock_fake(
    monkeypatch: pytest.MonkeyPatch, gh_edge: ProcessFake
) -> None:
    """`gh_edge` answers the rate limiter's waits with the `clock` fixture, so the one-second
    interval between two gh writes of a command test takes no real time (#4666)."""
    stdlib_waits: list[float] = []
    monkeypatch.setattr(time, "sleep", stdlib_waits.append)
    gh_edge.answer(["gh", "issue", "comment"], ProcessAnswer(stdout=""))
    for _ in range(2):
        run_gh(["issue", "comment", "1", "--body", "a comment"])
    assert (len(gh_edge.calls), stdlib_waits) == (2, [])


def test_a_read_does_not_wait_out_another_resources_quota_reset(clock: ClockFake) -> None:
    """With core's quota spent, a core write waits for core's reset and a GraphQL write after it
    keeps the interval, but a GraphQL read is paced by the GraphQL quota alone."""
    now = 1_000_000.0
    clock.move_to(now)
    limiter = _write_pacing_limiter(now, core_remaining=0)
    sleeps = []
    for resource, is_mutation in (("core", True), ("graphql", True), ("graphql", False)):
        clock.move_to(now)
        sleeps.append(limiter.acquire(resource, is_mutation=is_mutation))
    assert sleeps == [3600.0, 3601.0, pytest.approx(1.72, abs=0.01)]


def _graphql_answer(cost: int, remaining: int) -> str:
    rate_limit = {
        "cost": cost,
        "limit": 5000,
        "remaining": remaining,
        "used": 5000 - remaining,
        "resetAt": "2099-01-01T00:00:00Z",
    }
    return json.dumps({"data": {"rateLimit": rate_limit, "viewer": {"login": "x"}}})


def test_run_gh_charges_graphql_by_the_points_the_response_reports(
    process_fake: ProcessFake,
) -> None:
    """A GraphQL response that reports `rateLimit.cost` charges the limiter that many points
    and sets the points left; one that reports nothing charges no points, its estimate (2)
    taken from the points left instead (#1125)."""
    answers = iter(
        [
            ProcessAnswer(stdout=_graphql_answer(7, 4000)),
            ProcessAnswer(stdout=_graphql_answer(12, 3988)),
            ProcessAnswer(stdout=json.dumps({"data": {}})),
        ]
    )
    process_fake.answer(
        ["gh", "api", "graphql"], ProcessAnswer(side_effect=lambda call: next(answers))
    )

    query = ["api", "graphql", "-f", "query=query { viewer { login } }"]
    limiter = get_github_rate_limiter()
    charged = []
    for _ in range(3):
        run_gh(query)
        charged.append(limiter.points_charged("graphql"))
    assert (charged, limiter.get_quota("graphql").remaining) == ([7, 19, 19], 3986)


# ── A call at a quota window's reset (#1364) ──────────────────────────────────

# 2026-10-08T12:00:00Z. GitHub's `reset` is whole epoch seconds.
_RESET = 1_791_460_800.0
_ISSUES = ["api", "repos/o/r/issues"]
_RATE_LIMIT = ["api", "rate_limit"]
_REAL_RUN = subprocess.run


class _GhAtTheReset:
    """gh faked at the process edge: `gh api rate_limit` answers `resources`, exits with the
    status and stderr of `refusal`, or with `times_out` runs past its timeout, and any other gh
    command answers `[]`. Every gh argv is recorded, from any thread."""

    def __init__(
        self,
        resources: dict[str, Any],
        *,
        refusal: tuple[int, str] | None = None,
        times_out: bool = False,
    ) -> None:
        self.process_fake = cast(ProcessFake, get_process_runner())
        self.resources = resources
        self.refusal = refusal
        self.times_out = times_out

        def rate_limit_effect(call: ProcessCall) -> ProcessAnswer:
            if self.times_out:
                raise subprocess.TimeoutExpired(list(call.argv), call.timeout)
            if self.refusal is not None:
                return ProcessAnswer(returncode=self.refusal[0], stderr=self.refusal[1])
            return ProcessAnswer(stdout=json.dumps({"resources": self.resources}))

        self.process_fake.answer(
            ["gh", "api", "rate_limit"], ProcessAnswer(side_effect=rate_limit_effect)
        )
        self.process_fake.answer(
            lambda call: call.argv[0] == "gh" and list(call.argv[1:3]) != ["api", "rate_limit"],
            ProcessAnswer(stdout="[]"),
        )

    @property
    def argvs(self) -> list[list[str]]:
        return [list(call.argv[1:]) for call in self.process_fake.calls if call.argv[0] == "gh"]

    def refreshes(self) -> int:
        return sum(
            1 for call in self.process_fake.calls if list(call.argv[1:3]) == ["api", "rate_limit"]
        )

    def commands(self) -> list[list[str]]:
        return [
            list(call.argv[1:])
            for call in self.process_fake.calls
            if list(call.argv[1:3]) != ["api", "rate_limit"]
        ]


def _window(remaining: int, reset: float, limit: int = 5000) -> dict[str, int]:
    return {"limit": limit, "remaining": remaining, "used": limit - remaining, "reset": int(reset)}


@contextmanager
def _clock_at(
    clock: ClockFake, now: float, gh: _GhAtTheReset, *, stored_core_reset: float
) -> Iterator[ClockFake]:
    """Freeze the clock at `now` with gh faked, store a `core` window that resets at
    `stored_core_reset`, and yield the recorder of every wait."""
    clock.move_to(now)
    clock.waits.clear()
    get_github_rate_limiter().update_quota(
        "core", remaining=7, limit=5000, used=4993, reset_epoch=stored_core_reset
    )
    yield clock


def test_a_call_just_past_a_reset_waits_out_the_reset_second(
    caplog: pytest.LogCaptureFixture, clock: ClockFake
) -> None:
    """GitHub still reports the window that reset 0.5 s ago: the call refreshes once, waits until a
    second past that reset and runs, logging the boundary once. The request is not counted against
    the old window."""
    caplog.set_level(logging.DEBUG, logger="devops_cli.github.rate_limiter")
    gh = _GhAtTheReset({"core": _window(7, _RESET)})
    with _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET):
        proc = run_gh(_ISSUES)
        core = get_github_rate_limiter().get_quota("core")
    boundary = [r.getMessage() for r in caplog.records if "quota window reset" in r.getMessage()]
    assert (
        proc.returncode,
        gh.refreshes(),
        gh.commands(),
        clock.waits,
        (core.remaining, core.used),
        boundary,
    ) == (
        0,
        1,
        [_ISSUES],
        [0.5],
        (7, 4993),
        [
            "[RateLimit] 'core' quota window reset at 2026-10-08T12:00:00Z, 0.50s ago; "
            "waiting until at least 2026-10-08T12:00:01Z"
        ],
    )
    reset_levels = [r.levelno for r in caplog.records if "quota window reset" in r.getMessage()]
    assert reset_levels == [logging.DEBUG]


def test_a_call_after_an_idle_hour_paces_from_the_new_window(clock: ClockFake) -> None:
    """A stored window that ended an hour ago refreshes into the new one and paces from it:
    3,600 s over 5,000 requests is 0.72 s, with no clock error."""
    gh = _GhAtTheReset({"core": _window(5000, _RESET + 3600.0)})
    with _clock_at(clock, _RESET, gh, stored_core_reset=_RESET - 3600.0):
        proc = run_gh(_ISSUES)
    waits = [round(wait, 2) for wait in clock.waits]
    assert (proc.returncode, gh.refreshes(), gh.commands(), waits) == (0, 1, [_ISSUES], [0.72])


def test_a_clock_within_the_bound_past_the_reset_runs_and_refreshes_again(
    clock: ClockFake,
) -> None:
    """The clock is 2 s past a reset GitHub keeps repeating: each call runs with no wait, and the
    next call refreshes again before it runs."""
    gh = _GhAtTheReset({"core": _window(7, _RESET)})
    with _clock_at(clock, _RESET + 2.0, gh, stored_core_reset=_RESET):
        codes = [run_gh(_ISSUES).returncode, run_gh(_ISSUES).returncode]
    assert (codes, gh.argvs, clock.waits) == (
        [0, 0],
        [_RATE_LIMIT, _ISSUES, _RATE_LIMIT, _ISSUES],
        [],
    )


def test_a_clock_past_the_bound_fails_closed_naming_both_clocks(clock: ClockFake) -> None:
    """GitHub's fresh answer resets 60 s before the local clock: the clocks disagree, the error
    names the reset, the clock and the gap, carries no `reset_epoch` a pause could key on, and the
    command never runs."""
    gh = _GhAtTheReset({"core": _window(7, _RESET)})
    with (
        _clock_at(clock, _RESET + 60.0, gh, stored_core_reset=_RESET),
        pytest.raises(GitHubRateLimitError) as raised,
    ):
        run_gh(_ISSUES)
    details = raised.value.details
    assert (
        raised.value.message,
        {key: details.get(key) for key in ("reported_reset", "local_clock", "gap_seconds")},
        "reset_epoch" in details,
        gh.commands(),
        clock.waits,
    ) == (
        "The local clock and GitHub's disagree: GitHub's 'core' quota window reset at "
        "2026-10-08T12:00:00Z and the local clock reads 2026-10-08T12:01:00Z, 60.00s past it, "
        "more than the 5s they may differ. Correct the local clock.",
        {
            "reported_reset": "2026-10-08T12:00:00Z",
            "local_clock": "2026-10-08T12:01:00Z",
            "gap_seconds": "60.00",
        },
        False,
        [],
        [],
    )


def test_a_failed_refresh_fails_closed_naming_the_gh_error(clock: ClockFake) -> None:
    """`gh api rate_limit` exits 1 with a 502: the unread error names gh's failure and the
    command never runs."""
    gh = _GhAtTheReset({}, refusal=(1, "HTTP 502: Bad Gateway"))
    with (
        _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET),
        pytest.raises(GitHubOperationError) as raised,
    ):
        run_gh(_ISSUES)
    assert (
        type(raised.value),
        raised.value.message,
        gh.refreshes(),
        gh.commands(),
        clock.waits,
    ) == (
        GitHubUnreadError,
        "Failed to refresh rate limits from GitHub API: HTTP 502: Bad Gateway",
        1,
        [],
        [],
    )


@pytest.mark.parametrize(
    ("refusal", "error", "status"),
    [
        pytest.param(
            (1, "gh: Bad credentials (HTTP 401)"), GitHubUnauthenticatedError, 401, id="401"
        ),
        pytest.param(
            (4, "To get started with GitHub CLI, please run:  gh auth login"),
            GitHubUnauthenticatedError,
            None,
            id="exit-4",
        ),
        pytest.param(
            (1, "gh: API rate limit exceeded for user ID 1. (HTTP 403)"),
            GitHubRateLimitError,
            403,
            id="rate-limited",
        ),
        pytest.param((1, ""), GitHubUnreadError, None, id="silent"),
    ],
)
def test_a_failed_refresh_raises_the_class_the_gh_classifier_names_or_unread(
    clock: ClockFake,
    refusal: tuple[int, str],
    error: type[GitHubOperationError],
    status: int | None,
) -> None:
    """A failed refresh raises the class the gh classifier names: GitHub refusing gh's token
    (HTTP 401) or gh exiting 4 ("requires authentication") the unauthenticated error, a rate
    limit the rate-limit error; a failure it names no class for leaves the quota unread. Each
    carries gh's exit status and the status gh wrote, as ints, and the command never runs."""
    gh = _GhAtTheReset({}, refusal=refusal)
    with (
        _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET),
        pytest.raises(GitHubOperationError) as raised,
    ):
        run_gh(_ISSUES)
    details = raised.value.details
    assert (
        type(raised.value),
        details.get("status"),
        details["exit_code"],
        details["operation"],
        gh.commands(),
    ) == (error, status, refusal[0], "refresh_quota", [])


def test_a_refresh_that_times_out_leaves_the_quota_unread(clock: ClockFake) -> None:
    """`gh api rate_limit` running past its timeout raises the unread error naming the
    timeout, not a raw `TimeoutExpired`, and the command never runs."""
    gh = _GhAtTheReset({}, times_out=True)
    with (
        _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET),
        pytest.raises(GitHubOperationError) as raised,
    ):
        run_gh(_ISSUES)
    assert (
        type(raised.value),
        raised.value.details["operation"],
        "gh api rate_limit timed out after" in raised.value.message,
        gh.refreshes(),
        gh.commands(),
    ) == (GitHubUnreadError, "refresh_quota", True, 1, [])


def test_an_empty_refresh_answer_leaves_the_quota_unread(clock: ClockFake) -> None:
    """`gh api rate_limit` exiting 0 with nothing on stdout raises the unread error, so a
    caller that stops on a rate limit, such as intake, does not stop on it, and the command
    never runs."""
    gh = _GhAtTheReset({}, refusal=(0, ""))
    with (
        _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET),
        pytest.raises(GitHubOperationError) as raised,
    ):
        run_gh(_ISSUES)
    assert (
        type(raised.value),
        raised.value.message,
        raised.value.details["operation"],
        gh.refreshes(),
        gh.commands(),
    ) == (GitHubUnreadError, "GitHub rate_limit API returned empty output", "refresh_quota", 1, [])


def test_an_answer_without_the_resource_fails_closed_over_a_stale_entry(clock: ClockFake) -> None:
    """The stored `core` window reset 0.5 s ago and GitHub's answer lists only `graphql` and
    `search`: the error names `core` and the listed resources, and the command never runs."""
    gh = _GhAtTheReset(
        {"graphql": _window(4000, _RESET + 1800.0), "search": _window(30, _RESET + 60.0, limit=30)}
    )
    with (
        _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET),
        pytest.raises(GitHubRateLimitError) as raised,
    ):
        run_gh(_ISSUES)
    details = raised.value.details
    assert (
        raised.value.message,
        details.get("reported_resources"),
        "reset_epoch" in details,
        gh.commands(),
        clock.waits,
    ) == (
        "GitHub's rate_limit answer has no 'core' quota with remaining and reset; "
        "it reports: graphql, search",
        "graphql, search",
        False,
        [],
        [],
    )


def test_two_workers_at_the_reset_both_wait_it_out_and_run(clock: ClockFake) -> None:
    """Two threads call `run_gh` at the boundary of the first case: each refreshes, waits 0.5 s
    and runs its command, and neither raises."""
    gh = _GhAtTheReset({"core": _window(7, _RESET)})
    with (
        _clock_at(clock, _RESET + 0.5, gh, stored_core_reset=_RESET),
        clock.concurrent_sleeps(2),
        ThreadPoolExecutor(max_workers=2) as workers,
    ):
        codes = list(workers.map(lambda _: run_gh(_ISSUES).returncode, range(2)))
    assert (codes, gh.refreshes(), gh.commands(), clock.waits) == (
        [0, 0],
        2,
        [_ISSUES, _ISSUES],
        [0.5, 0.5],
    )


# ── A rate-limit check whose output a gh flag changes (#1886) ─────────────────

_ANSWER = {"resources": {"core": _window(4830, _RESET), "graphql": _window(4321, _RESET)}}
_BODY = json.dumps(_ANSWER)


def _gh_printing(stdout: str, argvs: list[list[str]]) -> Any:
    """gh faked at the process edge: each gh command prints `stdout`, exits 0 and is recorded in
    `argvs`. A command that is not gh runs for real, as `_GhAtTheReset` lets it."""

    def gh(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[0] != "gh":
            return _REAL_RUN(cmd, **kwargs)
        argvs.append(list(cmd[1:]))
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    return gh


def _quotas() -> dict[str, tuple[int | None, float | None]]:
    limiter = get_github_rate_limiter()
    return {
        resource: (limiter.get_quota(resource).remaining, limiter.get_quota(resource).reset_epoch)
        for resource in ("core", "graphql")
    }


@pytest.mark.parametrize(
    ("flags", "printed"),
    [
        pytest.param(["--jq", ".resources.graphql.remaining"], "4321\n", id="jq"),
        pytest.param(["-q", ".resources.graphql.remaining"], "4321\n", id="q"),
        pytest.param(["--template", "{{.resources.graphql.remaining}}"], "4321", id="template"),
        pytest.param(["-t", "{{.resources.graphql.remaining}}"], "4321", id="t"),
        pytest.param(["--paginate", "--slurp"], f"[{_BODY}]\n", id="slurp"),
        pytest.param(
            ["--verbose"],
            "* Request to https://api.github.com/rate_limit\n> GET /rate_limit HTTP/1.1\n\n"
            f"< HTTP/2.0 200 OK\n\n{_BODY}\n* Request took 1ms\n",
            id="verbose",
        ),
        pytest.param(["--silent"], "", id="silent"),
    ],
)
def test_a_rate_limit_check_whose_output_a_flag_changes_returns_it_and_reads_no_quota(
    flags: list[str], printed: str, process_fake: ProcessFake
) -> None:
    """With an output flag, gh prints something other than the /rate_limit answer: `run_gh`
    returns what gh printed, runs gh once, and keeps the stored quotas."""
    before = _quotas()
    process_fake.answer(["gh"], ProcessAnswer(stdout=printed))
    proc = run_gh(["api", "rate_limit", *flags])
    argvs = [list(call.argv[1:]) for call in process_fake.calls]
    assert (proc.returncode, proc.stdout, argvs, _quotas()) == (
        0,
        printed,
        [["api", "rate_limit", *flags]],
        before,
    )


@pytest.mark.parametrize(
    ("flags", "printed"),
    [
        pytest.param([], _BODY, id="plain"),
        pytest.param(
            ["--include"], f"HTTP/2.0 200 OK\nContent-Type: application/json\n\n{_BODY}", id="i"
        ),
        pytest.param(["--paginate"], _BODY, id="paginate"),
    ],
)
def test_a_rate_limit_check_that_prints_the_answer_reads_the_quota_from_it(
    flags: list[str], printed: str, process_fake: ProcessFake
) -> None:
    """gh prints the /rate_limit answer whole, after the status line and headers `--include`
    adds: `run_gh` stores the quota of each resource it reports."""
    process_fake.answer(["gh"], ProcessAnswer(stdout=printed))
    proc = run_gh(["api", "rate_limit", *flags])
    argvs = [list(call.argv[1:]) for call in process_fake.calls]
    assert (proc.returncode, argvs, _quotas()) == (
        0,
        [["api", "rate_limit", *flags]],
        {"core": (4830, _RESET), "graphql": (4321, _RESET)},
    )


# ── No burst ceiling stall (#1118) ──────────────────────────────────────────


def test_sixty_one_reads_do_not_stall_behind_a_fixed_burst_window(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """Verify 61 consecutive gh reads do not stall behind a fixed burst ceiling.

    Before removing ratelimit, the 61st call triggers sleep_and_retry, asking for
    the remainder of the 60s window (~59s).
    """
    limiter = get_github_rate_limiter()
    limiter.update_quota("core", remaining=5000, limit=5000, reset_epoch=time.time() + 60.0)

    process_fake.answer(["gh", "api", "repos/o/r"], ProcessAnswer(stdout="{}"))
    for _ in range(61):
        run_gh(["api", "repos/o/r"])

    stalls = [wait for wait in clock.waits if wait >= 1.0]
    assert (len(process_fake.calls), len(clock.waits), stalls) == (61, 61, [])


def test_parallel_callers_stay_spaced_across_threads(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """Two threads calling run_gh stay spaced by quota spacing across threads. Both pauses are
    held until each thread has its own, so neither thread moves the clock under the other."""
    barrier = threading.Barrier(2)
    process_fake.answer(["gh", "pr", "list"], ProcessAnswer(stdout="[]"))

    def worker() -> None:
        barrier.wait()
        run_gh(["pr", "list"])

    with clock.concurrent_sleeps(2):
        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

    assert len(clock.waits) == 2
    assert max(clock.waits) - min(clock.waits) >= 0.5


def test_paginate_without_endpoint_calls_acquire(process_fake: ProcessFake) -> None:
    """Non-exempt gh command without an endpoint still calls acquire before starting gh."""
    process_fake.answer(["gh", "api", "--paginate"], ProcessAnswer(stdout="[]"))
    limiter = get_github_rate_limiter()
    original_acquire = limiter.acquire
    acquire_calls: list[Any] = []

    def spy_acquire(*args: Any, **kwargs: Any) -> float:
        acquire_calls.append((args, kwargs))
        return 0.0

    setattr(limiter, "acquire", spy_acquire)
    try:
        proc = run_gh(["api", "--paginate"])
    finally:
        setattr(limiter, "acquire", original_acquire)

    assert proc.returncode == 0
    assert len(acquire_calls) == 1
    assert len(process_fake.calls) == 1


def test_identity_cache_root_resolves_outside_working_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The identity cache root resolves under platform user cache dir, not in the git repo."""
    from platformdirs import user_cache_dir

    from devops_cli.config.constants import CONST_APP_NAME
    from devops_cli.github.rate_limiter import resolve_identity_cache_dir

    repo_dir = tmp_path / "working-repo"
    repo_dir.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    monkeypatch.chdir(repo_dir)

    identity_dir = resolve_identity_cache_dir("fixed-identity")
    expected_parent = Path(user_cache_dir(CONST_APP_NAME))

    assert not identity_dir.is_relative_to(repo_dir)
    assert identity_dir.parent == expected_parent


def test_identity_scoped_quota_path() -> None:
    """The quota ledger path keeps the identity digest directory under the user cache root."""
    from devops_cli.github.rate_limiter import (
        github_identity,
        resolve_identity_cache_dir,
        resolve_quota_cache_path,
    )

    quota_path = resolve_quota_cache_path()
    identity = github_identity().key
    assert quota_path.parent == resolve_identity_cache_dir(identity)
    assert quota_path.name == "gh_quota.json"


def test_rate_limit_command_writes_no_cache_file_in_working_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, process_fake: ProcessFake
) -> None:
    """devops gh api rate_limit writes no files under a working repository without .data/ ignore."""
    from typer.testing import CliRunner

    from devops_cli.commands.gh import app

    repo_dir = tmp_path / "clean-repo"
    repo_dir.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    (repo_dir / "README.md").write_text("clean\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo_dir, check=True)
    monkeypatch.chdir(repo_dir)
    monkeypatch.delenv("DEVOPS_CLI_DATA_DIR", raising=False)
    reset_github_rate_limiter()

    mock_payload = {
        "resources": {
            "core": {
                "limit": 5000,
                "used": 0,
                "remaining": 5000,
                "reset": int(time.time()) + 3600,
            },
            "graphql": {
                "limit": 5000,
                "used": 0,
                "remaining": 5000,
                "reset": int(time.time()) + 3600,
            },
        }
    }
    process_fake.answer(["gh", "api", "rate_limit"], ProcessAnswer(stdout=json.dumps(mock_payload)))

    runner = CliRunner()
    result = runner.invoke(app, ["api", "rate_limit"])
    assert result.exit_code == 0

    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        check=True,
    )
    assert status.stdout.strip() == ""


def test_rate_limiter_rejects_negative_timing_options_and_negative_points(tmp_path: Path) -> None:
    """Negative timing arguments and negative GraphQL point charges raise `ValidationError` (#1877)."""
    from devops_cli.exceptions.validation import ValidationError

    persist = tmp_path / "quota.json"
    for bad_kwargs in (
        {"mutation_min_interval": -1.0},
        {"quota_max_age": -1.0},
        {"secondary_rate_wait": -1.0},
        {"secondary_max_cap": -1.0},
        {"max_rate_limit_wait": -1.0},
    ):
        with pytest.raises(ValidationError, match="non-negative"):
            GitHubRateLimiter(persist_path=persist, **bad_kwargs)

    limiter = GitHubRateLimiter(persist_path=persist)
    with pytest.raises(ValidationError, match="charged points"):
        limiter.charge_points("graphql", -1)


def test_a_hold_of_one_limiter_waits_a_second_limiter_of_the_same_ledger(
    tmp_path: Path, clock: ClockFake
) -> None:
    """A hold recorded on a persisted ledger waits a second limiter reading the same file (#7934)."""
    cache_file = tmp_path / "gh_quota.json"
    limiter_a = GitHubRateLimiter(persist_path=cache_file)
    limiter_b = GitHubRateLimiter(persist_path=cache_file)

    recorded = limiter_a.hold_for_rate_limit(30.0, resource="core")
    waited = limiter_b.wait_hold()
    again = limiter_b.wait_hold()

    assert (
        recorded,
        waited,
        again,
        clock.waits,
        limiter_b.get_total_throttles(),
        limiter_b.get_total_wait_seconds(),
    ) == (30.0, 30.0, 0.0, [30.0], 1, 30.0)


def test_a_rate_limit_with_no_retry_after_holds_the_secondary_wait(
    tmp_path: Path, clock: ClockFake
) -> None:
    """A rate-limited hold that names no retry-after waits the 60 s floor and counts once (#7934)."""
    from devops_cli.config.defaults import DEFAULT_GH_SECONDARY_RATE_WAIT

    cache_file = tmp_path / "gh_quota.json"
    limiter_a = GitHubRateLimiter(persist_path=cache_file)
    limiter_b = GitHubRateLimiter(persist_path=cache_file)

    recorded = limiter_a.hold_for_rate_limit(None, resource="core")
    waited = limiter_b.wait_hold()

    assert (
        recorded,
        waited,
        clock.waits,
        limiter_b.get_total_throttles(),
        limiter_b.get_total_wait_seconds(),
    ) == (
        DEFAULT_GH_SECONDARY_RATE_WAIT,
        DEFAULT_GH_SECONDARY_RATE_WAIT,
        [DEFAULT_GH_SECONDARY_RATE_WAIT],
        1,
        DEFAULT_GH_SECONDARY_RATE_WAIT,
    )


def test_gh_api_args_tracks_include_flag() -> None:
    """`parse_gh_api_args` records whether `-i` or `--include` was passed (#8511)."""
    from devops_cli.github.request_classifier import parse_gh_api_args

    plain = parse_gh_api_args(["repos/o/r"])
    short = parse_gh_api_args(["-i", "repos/o/r"])
    long_opt = parse_gh_api_args(["repos/o/r", "--include"])
    assert (
        plain is not None and plain.include,
        short is not None and short.include,
        long_opt is not None and long_opt.include,
    ) == (False, True, True)


def test_parse_gh_include_output_parses_headers_and_ignores_plain_bodies() -> None:
    """`parse_gh_include_output` splits HTTP head/body cleanly and leaves plain output intact (#8511)."""
    from devops_cli.github.rate_limiter import parse_gh_include_output

    raw = (
        "HTTP/2.0 429 Too Many Requests\r\n"
        "X-RateLimit-Remaining: 0\r\n"
        "Retry-After: 12\r\n"
        'ETag: "abc"\r\n'
        "\r\n"
        '{"message": "rate limit"}\n\nRetry-After: 999'
    )
    status, headers, body = parse_gh_include_output(raw)
    plain = "X-RateLimit-Remaining: 0\n\nRetry-After: 99"
    assert (
        status,
        headers,
        body,
        parse_gh_include_output(plain),
        parse_gh_include_output(""),
    ) == (
        429,
        {"x-ratelimit-remaining": "0", "retry-after": "12", "etag": '"abc"'},
        '{"message": "rate limit"}\n\nRetry-After: 999',
        (None, {}, plain),
        (None, {}, ""),
    )


def test_run_gh_reads_headers_only_when_include_is_set(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """Header-like lines in plain command bodies or stderr never update the rate-limit ledger (#8511)."""
    limiter = get_github_rate_limiter()
    future = int(time.time()) + 1800
    body_with_fake_headers = (
        "X-RateLimit-Remaining: 12\r\n"
        f"X-RateLimit-Reset: {future}\r\n"
        "Retry-After: 99\r\n\r\n"
        "issue comment text"
    )
    process_fake.answer(
        ["gh", "api", "repos/o/r/issues/1/comments"],
        ProcessAnswer(returncode=0, stdout=body_with_fake_headers),
    )
    run_gh(["api", "repos/o/r/issues/1/comments"])
    remaining_after_plain = limiter.get_quota("core").remaining

    process_fake.answer(
        ["gh", "api", "-i", "repos/o/r/issues"],
        ProcessAnswer(
            returncode=0,
            stdout=(
                "HTTP/2.0 200 OK\r\n"
                "X-RateLimit-Remaining: 4321\r\n"
                f"X-RateLimit-Reset: {future}\r\n"
                "\r\n[]"
            ),
        ),
    )
    run_gh(["api", "-i", "repos/o/r/issues"])
    assert (
        remaining_after_plain,
        limiter.get_quota("core").remaining,
        all(w < 5.0 for w in clock.waits),
    ) == (
        4999,
        4321,
        True,
    )


def test_run_gh_ignores_retry_after_prose_in_stderr_without_include(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, process_fake: ProcessFake
) -> None:
    """Without `--include`, stderr prose mentioning `Retry-After: 5` uses secondary backoff (#8511)."""
    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)
    answers = iter(
        [
            ProcessAnswer(
                returncode=1,
                stderr="gh: Please retry your request again later. Retry-After: 5",
            ),
            ProcessAnswer(returncode=0, stdout="[]"),
        ]
    )
    process_fake.answer(
        ["gh", "api", "issues"], ProcessAnswer(side_effect=lambda _call: next(answers))
    )
    res = run_gh(["api", "issues"], max_retries=2)
    assert (res.returncode, max(clock.waits) >= limiter.secondary_rate_wait) == (0, True)


def test_run_gh_exhausted_rate_limit_retries_logs_warning_and_holds_identity(
    monkeypatch: pytest.MonkeyPatch,
    clock: ClockFake,
    process_fake: ProcessFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Exhausting `max_retries` sleeps twice via `clock.sleep`, logs INFO+WARNING, and holds (#8511)."""
    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)
    replies = iter(
        [
            ProcessAnswer(
                returncode=1,
                stdout="HTTP/2 429 Too Many Requests\r\nRetry-After: 10\r\n\r\n{}",
                stderr="gh: HTTP 429",
            ),
            ProcessAnswer(
                returncode=1,
                stdout="HTTP/2 429 Too Many Requests\r\nRetry-After: 12\r\n\r\n{}",
                stderr="gh: HTTP 429",
            ),
            ProcessAnswer(
                returncode=1,
                stdout="HTTP/2 429 Too Many Requests\r\nRetry-After: 15\r\n\r\n{}",
                stderr="gh: HTTP 429",
            ),
        ]
    )
    process_fake.answer(
        ["gh", "api", "-i", "issues"], ProcessAnswer(side_effect=lambda _call: next(replies))
    )
    with caplog.at_level(logging.INFO, logger="devops_cli.github.rate_limiter"):
        res = run_gh(["api", "-i", "issues"], max_retries=2)

    clock.waits.clear()
    held = limiter.wait_hold()
    info_logs = [
        r
        for r in caplog.records
        if r.levelno == logging.INFO and "Rate limit encountered" in r.getMessage()
    ]
    warn_logs = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert (
        res.returncode,
        len(process_fake.calls),
        len(info_logs),
        len(warn_logs),
        held > 0.0,
    ) == (1, 3, 2, 1, True)


def test_run_gh_retry_after_exceeding_max_wait_raises_after_one_call(
    monkeypatch: pytest.MonkeyPatch, clock: ClockFake, process_fake: ProcessFake
) -> None:
    """`Retry-After` in `--include` headers above `max_rate_limit_wait` raises immediately (#8511)."""
    limiter = get_github_rate_limiter()
    monkeypatch.setattr(limiter, "min_interval", 0.01)
    monkeypatch.setattr(limiter, "max_rate_limit_wait", 10.0)
    process_fake.answer(
        ["gh", "api", "-i", "issues"],
        ProcessAnswer(
            returncode=1,
            stdout="HTTP/2 429 Too Many Requests\r\nRetry-After: 60\r\n\r\n{}",
            stderr="gh: HTTP 429",
        ),
    )
    with pytest.raises(GitHubRateLimitError, match="exceeds max_rate_limit_wait"):
        run_gh(["api", "-i", "issues"], max_retries=2)
    assert len(process_fake.calls) == 1
    assert all(w < 10.0 for w in clock.waits)


def test_ledger_lock_uses_singleton_filelock(tmp_path: Path) -> None:
    """`GitHubRateLimiter._ledger_lock` is a singleton FileLock on `<ledger>.lock`, else nullcontext (#8516)."""
    from contextlib import nullcontext

    from filelock import FileLock

    ledger = tmp_path / "quota.json"
    limiter = GitHubRateLimiter(persist_path=ledger)
    unpersisted = GitHubRateLimiter(persist_path=None)

    expected_lock = FileLock(ledger.with_suffix(".lock"), is_singleton=True)
    assert (
        isinstance(limiter._ledger_lock, FileLock),
        limiter._ledger_lock is expected_lock,
        Path(limiter._ledger_lock.lock_file) == ledger.with_suffix(".lock"),
        isinstance(unpersisted._ledger_lock, nullcontext),
    ) == (True, True, True, True)


def test_stale_limiter_record_throttle_preserves_disk_state(tmp_path: Path) -> None:
    """Stale `record_throttle` syncs disk first and merges both throttles and request counts (#8516)."""
    ledger = tmp_path / "quota.json"
    now = time.time()
    writer = GitHubRateLimiter(persist_path=ledger)
    writer.update_quota("core", remaining=100, limit=5000, used=10, reset_epoch=now + 3600.0)
    writer.record_utilization("core")
    stale = GitHubRateLimiter(persist_path=ledger)

    # First limiter records a second utilization and a throttle after `stale` was constructed.
    writer.record_utilization("core")
    writer.record_throttle(2.0, resource="core")

    # Stale limiter now records another throttle; it must not overwrite writer's counts.
    stale.record_throttle(3.0, resource="core")

    reader = GitHubRateLimiter(persist_path=ledger)
    assert (
        reader.get_total_throttles(),
        reader.get_total_wait_seconds(),
        reader.get_global_request_count(),
    ) == (2, 5.0, 2)


def test_lock_failure_raises_github_operation_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Blocked ledger lock parent fails closed with `GitHubOperationError` naming `.lock` path (#8516)."""
    blocker = tmp_path / "not_a_directory"
    blocker.write_text("file", encoding="utf-8")
    ledger = blocker / "quota.json"
    lock_path = ledger.with_suffix(".lock")
    limiter = GitHubRateLimiter(persist_path=ledger)

    # Seed `gh api rate_limit` so on main the unguarded fallback fails on missing error, not ProcessFake.
    process_fake.answer(
        ["gh", "api", "rate_limit"],
        ProcessAnswer(
            returncode=0,
            stdout=json.dumps(
                {
                    "resources": {
                        "core": {"limit": 5000, "remaining": 4999, "used": 1, "reset": 9999999999}
                    }
                }
            ),
        ),
    )

    with pytest.raises(GitHubOperationError) as acquire_err:
        limiter.acquire("core")
    with pytest.raises(GitHubOperationError) as update_err:
        limiter.update_quota("core", remaining=4000, limit=5000, reset_epoch=time.time() + 3600.0)

    assert (
        str(lock_path) in str(acquire_err.value.details),
        str(lock_path) in str(update_err.value.details),
    ) == (True, True)


def test_save_disk_quota_directory_raises_github_operation_error(tmp_path: Path) -> None:
    """`save_disk_quota` fails closed with `GitHubOperationError` when target is a directory (#8516)."""
    from devops_cli.github.rate_limiter import save_disk_quota

    ledger_dir = tmp_path / "quota_dir"
    ledger_dir.mkdir()
    with pytest.raises(GitHubOperationError) as save_err:
        save_disk_quota({"core": QuotaState(remaining=10)}, ledger_dir)
    assert str(ledger_dir) in str(save_err.value.details)


# Contended threads poll `filelock.FileLock` (`0.05 s` intervals) while another limiter persists (#8516).
@pytest.mark.real_sleep
def test_two_limiters_on_one_ledger_across_threads(tmp_path: Path) -> None:
    """Concurrent `record_utilization` across two limiters preserves all increments (#8516)."""
    ledger = tmp_path / "quota.json"
    now = time.time()
    seed = GitHubRateLimiter(persist_path=ledger)
    seed.update_quota("core", remaining=500, limit=5000, used=0, reset_epoch=now + 3600.0)

    limiter_a = GitHubRateLimiter(persist_path=ledger)
    limiter_b = GitHubRateLimiter(persist_path=ledger)
    barrier = threading.Barrier(2, timeout=5.0)

    def worker(lim: GitHubRateLimiter) -> None:
        barrier.wait()
        for _ in range(10):
            lim.record_utilization("core")

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker, limiter_a), pool.submit(worker, limiter_b)]
        for future in futures:
            future.result(timeout=10.0)

    final = GitHubRateLimiter(persist_path=ledger)
    assert (final.get_quota("core").remaining, final.get_global_request_count()) == (480, 20)


_SERVER_ERROR = "gh: Server Error (HTTP 502)"
_COMMENT = "repos/octo/repo/issues/comments/7"


def _gh_api_answers(process_fake: ProcessFake, *answers: ProcessAnswer) -> None:
    """Answer each call of `gh api` with the next of `answers`, and the last one again after."""
    queue = list(answers)
    process_fake.answer(
        ["gh", "api"],
        ProcessAnswer(side_effect=lambda call: queue.pop(0) if len(queue) > 1 else queue[0]),
    )


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["api", "-X", "PATCH", _COMMENT, "-f", "body=x"], id="patch"),
        pytest.param(["api", "-X", "PUT", _COMMENT], id="put"),
        pytest.param(["api", "-X", "DELETE", _COMMENT], id="delete"),
        pytest.param(["api", _COMMENT], id="get"),
    ],
)
def test_run_gh_sends_a_safe_request_again_after_a_server_error(
    clock: ClockFake, process_fake: ProcessFake, argv: list[str]
) -> None:
    """A `gh api` PATCH, PUT, DELETE or GET whose stderr names HTTP 502 is sent again after the
    floor of a 5xx, and its second answer is the result (#9193)."""
    _gh_api_answers(
        process_fake,
        ProcessAnswer(returncode=1, stderr=_SERVER_ERROR),
        ProcessAnswer(returncode=0, stdout='{"id": 7}'),
    )
    result = run_gh(argv, max_retries=2)
    assert (result.returncode, result.stdout, len(process_fake.calls)) == (0, '{"id": 7}', 2)
    assert max(clock.waits) >= 1.0


def test_run_gh_holds_no_request_of_the_identity_for_a_server_error(
    process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 5xx is no rate limit, so the retry of a safe write puts no hold on the identity."""
    limiter = get_github_rate_limiter()
    _gh_api_answers(
        process_fake,
        ProcessAnswer(returncode=1, stderr=_SERVER_ERROR),
        ProcessAnswer(returncode=0, stdout="{}"),
    )
    held: list[float] = []
    monkeypatch.setattr(limiter, "hold_requests", held.append)
    run_gh(["api", "-X", "PATCH", _COMMENT, "-f", "body=x"])
    assert (held, len(process_fake.calls)) == ([], 2)


def test_run_gh_stops_a_safe_write_after_the_retries_of_a_server_error(
    process_fake: ProcessFake,
) -> None:
    """A PATCH that GitHub keeps failing is sent once and `max_retries` times, then its failure is
    the result."""
    _gh_api_answers(process_fake, ProcessAnswer(returncode=1, stderr=_SERVER_ERROR))
    result = run_gh(["api", "-X", "PATCH", _COMMENT, "-f", "body=x"], max_retries=2)
    assert (result.returncode, len(process_fake.calls)) == (1, 3)


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["api", "-X", "POST", "repos/octo/repo/issues", "-f", "title=x"], id="post"),
        pytest.param(["api", "repos/octo/repo/issues", "-f", "title=x"], id="post-by-fields"),
        pytest.param(
            ["api", "graphql", "-f", "query=mutation { addStar(input: {}) { clientMutationId } }"],
            id="post-graphql-mutation",
        ),
        pytest.param(["issue", "create", "--title", "x"], id="post-high-level-command"),
    ],
)
def test_run_gh_sends_an_unsafe_request_once_after_a_server_error(
    process_fake: ProcessFake, argv: list[str]
) -> None:
    """A POST, a request with fields, a GraphQL mutation and a high-level `gh` command are sent
    once: GitHub may have created what it failed to answer."""
    process_fake.answer(["gh"], ProcessAnswer(returncode=1, stderr=_SERVER_ERROR))
    result = run_gh(argv, max_retries=2)
    assert (result.returncode, len(process_fake.calls)) == (1, 1)


_TRUNCATED_REPLY = "gh: unexpected end of JSON input"
_NOT_FOUND = "gh: Not Found (HTTP 404)"
_ISSUE = "repos/octo/repo/issues/7"
_ISSUE_PATCH = ["api", "-X", "PATCH", _ISSUE, "-f", "title=x"]
_ISSUE_READ = ["api", _ISSUE]
_COMMENT_DELETE = ["api", "-X", "DELETE", _COMMENT]
_COMMENT_READ = ["api", _COMMENT]


def _write_answers(process_fake: ProcessFake, *answers: ProcessAnswer) -> None:
    """Answer each write with the next of `answers`, and the last one again after."""
    queue = list(answers)
    process_fake.answer(
        ["gh", "api"],
        ProcessAnswer(side_effect=lambda call: queue.pop(0) if len(queue) > 1 else queue[0]),
    )


def _read_back_answer(process_fake: ProcessFake, read: list[str], answer: ProcessAnswer) -> None:
    """Answer the read-back of `read` with `answer`. Register it after the write's answer, because
    the fake answers with the last answer that matches."""
    process_fake.answer(["gh", *read], answer)


def _sent(process_fake: ProcessFake) -> list[list[str]]:
    """The `gh` arguments of each call of the fake, with no leading `gh`."""
    return [list(call.argv[1:]) for call in process_fake.calls]


def test_run_gh_sends_a_safe_write_again_after_a_truncated_reply(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """A PATCH whose reply ended early is read back, and a read-back that answers another title
    proves that GitHub did not apply it, so `run_gh` sends the PATCH again after the floor of a
    5xx and returns the second answer (#9355)."""
    _write_answers(
        process_fake,
        ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY),
        ProcessAnswer(stdout='{"title": "x"}'),
    )
    _read_back_answer(process_fake, _ISSUE_READ, ProcessAnswer(stdout='{"title": "y"}'))

    result = run_gh(_ISSUE_PATCH, max_retries=2)

    assert (result.returncode, result.stdout) == (0, '{"title": "x"}')
    assert _sent(process_fake) == [_ISSUE_PATCH, _ISSUE_READ, _ISSUE_PATCH]
    assert max(clock.waits) >= 1.0


def test_run_gh_returns_the_read_back_after_a_truncated_reply(process_fake: ProcessFake) -> None:
    """A read-back that answers the written title proves that GitHub applied the PATCH, so the
    PATCH is sent once and the read-back body is the result (#9355)."""
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    _read_back_answer(process_fake, _ISSUE_READ, ProcessAnswer(stdout='{"title": "x"}'))

    result = run_gh(_ISSUE_PATCH, max_retries=2)

    assert (result.returncode, result.stdout) == (0, '{"title": "x"}')
    assert _sent(process_fake) == [_ISSUE_PATCH, _ISSUE_READ]


def test_run_gh_keeps_the_failure_after_a_truncated_reply_whose_read_back_fails(
    process_fake: ProcessFake,
) -> None:
    """A read-back that GitHub answers with a 5xx proves nothing, so the PATCH keeps its failure
    and is sent once (#9355)."""
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    _read_back_answer(process_fake, _ISSUE_READ, ProcessAnswer(returncode=1, stderr=_SERVER_ERROR))

    result = run_gh(_ISSUE_PATCH, max_retries=2)

    assert (result.returncode, result.stderr) == (1, _TRUNCATED_REPLY)
    assert _sent(process_fake) == [_ISSUE_PATCH, _ISSUE_READ]


def test_run_gh_keeps_the_failure_after_a_truncated_reply_whose_read_back_answers_404(
    process_fake: ProcessFake,
) -> None:
    """A 404 answer to the read-back of a PATCH proves nothing, so the PATCH keeps its failure and
    is sent once (#9355)."""
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    _read_back_answer(process_fake, _ISSUE_READ, ProcessAnswer(returncode=1, stderr=_NOT_FOUND))

    result = run_gh(_ISSUE_PATCH, max_retries=2)

    assert (result.returncode, result.stderr) == (1, _TRUNCATED_REPLY)
    assert _sent(process_fake) == [_ISSUE_PATCH, _ISSUE_READ]


def test_run_gh_returns_success_after_a_truncated_reply_to_a_delete_whose_object_is_gone(
    process_fake: ProcessFake,
) -> None:
    """A 404 answer to the read-back of a DELETE proves that GitHub removed the object, so the
    DELETE is sent once and the result is a success with no output (#9355)."""
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    _read_back_answer(process_fake, _COMMENT_READ, ProcessAnswer(returncode=1, stderr=_NOT_FOUND))

    result = run_gh(_COMMENT_DELETE, max_retries=2)

    assert (result.returncode, result.stdout) == (0, "")
    assert _sent(process_fake) == [_COMMENT_DELETE, _COMMENT_READ]


def test_run_gh_sends_a_delete_again_after_a_truncated_reply_whose_object_is_there(
    clock: ClockFake, process_fake: ProcessFake
) -> None:
    """A 200 answer to the read-back of a DELETE proves that GitHub did not remove the object, so
    the DELETE goes again (#9355)."""
    _write_answers(
        process_fake,
        ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY),
        ProcessAnswer(stdout=""),
    )
    _read_back_answer(process_fake, _COMMENT_READ, ProcessAnswer(stdout='{"id": 5}'))

    result = run_gh(_COMMENT_DELETE, max_retries=2)

    assert (result.returncode, result.stdout) == (0, "")
    assert _sent(process_fake) == [_COMMENT_DELETE, _COMMENT_READ, _COMMENT_DELETE]
    assert max(clock.waits) >= 1.0


def test_run_gh_sends_a_label_delete_once_after_a_truncated_reply(
    process_fake: ProcessFake,
) -> None:
    """A DELETE whose path has no GET route of the same object is sent once: a read-back of it
    would report a removal that never happened (#9355)."""
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    label_delete = ["api", "-X", "DELETE", f"{_ISSUE}/labels/bug"]

    result = run_gh(label_delete, max_retries=2)

    assert (result.returncode, _sent(process_fake)) == (1, [label_delete])


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["api", "-X", "POST", "repos/octo/repo/issues", "-f", "title=x"], id="post"),
        pytest.param(["api", "repos/octo/repo/issues", "-f", "title=x"], id="post-by-fields"),
        pytest.param(
            ["api", "graphql", "-f", "query=mutation { addStar(input: {}) { clientMutationId } }"],
            id="post-graphql-mutation",
        ),
    ],
)
def test_run_gh_sends_an_unsafe_request_once_after_a_truncated_reply(
    process_fake: ProcessFake, argv: list[str]
) -> None:
    """A REST POST and a GraphQL mutation apply a change twice, so `run_gh` sends neither again
    after a truncated reply and sends no read-back for it (#9355)."""
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))

    result = run_gh(argv, max_retries=2)

    assert (result.returncode, _sent(process_fake)) == (1, [argv])


def test_run_gh_keeps_the_failure_after_a_truncated_reply_whose_read_back_holds_no_field(
    process_fake: ProcessFake,
) -> None:
    """A secret PUT sends a key and a value, and the read-back of GitHub answers the metadata of
    the secret and no value, so no field compares and the PUT keeps its failure (#9355)."""
    secret = ["api", "-X", "PUT", "repos/octo/repo/actions/secrets/NAME", "--input", "-"]
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    _read_back_answer(
        process_fake,
        ["api", "repos/octo/repo/actions/secrets/NAME"],
        ProcessAnswer(stdout='{"name": "NAME"}'),
    )

    result = run_gh(
        secret,
        input='{"key": "k", "encrypted_value": "v"}',
        max_retries=2,
    )

    assert (result.returncode, result.stderr) == (1, _TRUNCATED_REPLY)
    assert _sent(process_fake) == [secret, ["api", "repos/octo/repo/actions/secrets/NAME"]]


def test_run_gh_reads_a_deleted_git_ref_at_the_exact_path_after_a_truncated_reply(
    process_fake: ProcessFake,
) -> None:
    """The plural path of a git ref answers 200 for a removed ref when another ref starts with its
    name, so the read-back uses the singular path, and its 404 proves the removal (#9355)."""
    ref_delete = ["api", "-X", "DELETE", "repos/octo/repo/git/refs/heads/topic"]
    ref_read = ["api", "repos/octo/repo/git/ref/heads/topic"]
    _write_answers(process_fake, ProcessAnswer(returncode=1, stderr=_TRUNCATED_REPLY))
    _read_back_answer(process_fake, ref_read, ProcessAnswer(returncode=1, stderr=_NOT_FOUND))

    result = run_gh(ref_delete, max_retries=2)

    assert (result.returncode, result.stdout) == (0, "")
    assert _sent(process_fake) == [ref_delete, ref_read]


def test_pace_wait_is_observed_including_zero_sleep(
    tmp_path: Path,
    clock: ClockFake,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`GitHubRateLimiter.acquire` observes pace sleeps (0 and non-zero) by resource and row (#9216)."""
    from devops_cli.github.rate_limiter import GitHubRateLimiter
    from devops_cli.github.request_scope import request_scope
    from devops_cli.telemetry.instruments import GITHUB_PACE_WAIT_SECONDS

    limiter = GitHubRateLimiter(
        persist_path=tmp_path / "quota.json",
        min_interval=0.0,
        mutation_min_interval=0.0,
    )
    now = time.time()
    limiter.update_quota("core", remaining=5000, limit=5000, reset_epoch=now + 3600)
    monkeypatch.setattr(limiter, "calculate_delay", lambda _sub="core": 0.0)

    with request_scope(repo="example/app", row="watch"):
        first = limiter.acquire("core")
        limiter._next_allowed_time["core"] = time.time() + 2.0
        second = limiter.acquire("core")

    assert first == 0.0
    assert second == pytest.approx(2.0, abs=0.05)

    points = [
        (
            {a["key"]: next(iter(a["value"].values())) for a in dp["attributes"]},
            int(dp["count"]),
            float(dp["sum"]),
        )
        for m in otlp.metrics
        if m["name"] == GITHUB_PACE_WAIT_SECONDS.name
        for dp in m["exponentialHistogram"]["dataPoints"]
    ]
    assert len(points) == 1
    attrs, count, total = points[0]
    assert attrs == {"resource": "core", "row": "watch"}
    assert count == 2
    assert total == pytest.approx(2.0, abs=0.05)


def test_ledger_lock_wait_is_observed(
    tmp_path: Path,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_hold_ledger_lock` observes lock acquisition wait time with operation and row (#9216)."""
    from devops_cli.github import rate_limiter as rl_mod
    from devops_cli.github.rate_limiter import GitHubRateLimiter
    from devops_cli.github.request_scope import request_scope
    from devops_cli.telemetry.instruments import GITHUB_LEDGER_LOCK_WAIT_SECONDS

    limiter = GitHubRateLimiter(persist_path=tmp_path / "quota.json", min_interval=0.0)
    now = [50.0]
    monkeypatch.setattr(rl_mod.time, "perf_counter", lambda: now[0])

    real_enter = limiter._ledger_lock.__enter__

    def _delayed_enter() -> Any:
        now[0] += 1.0
        return real_enter()

    monkeypatch.setattr(limiter._ledger_lock, "__enter__", _delayed_enter)
    limiter.update_quota("core", remaining=5000, limit=5000, reset_epoch=time.time() + 3600)

    with request_scope(repo="example/app", row="watch"):
        limiter.acquire("core")

    points = [
        (
            {a["key"]: next(iter(a["value"].values())) for a in dp["attributes"]},
            int(dp["count"]),
            float(dp["sum"]),
        )
        for m in otlp.metrics
        if m["name"] == GITHUB_LEDGER_LOCK_WAIT_SECONDS.name
        for dp in m["exponentialHistogram"]["dataPoints"]
    ]
    acquire_points = [
        (attrs, c, s) for attrs, c, s in points if attrs.get("operation") == "acquire"
    ]
    assert len(acquire_points) == 1
    attrs, count, total = acquire_points[0]
    assert attrs == {"operation": "acquire", "row": "watch"}
    assert count == 1
    assert total >= 1.0
