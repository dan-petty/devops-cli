"""Tests for `status="verdict"` vs `status="error"` on `gh pr checks` and `pr check-readiness` (#9658)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.merge_readiness import Blocker, BlockerKind, MergeReadiness
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import COMMAND_TOTAL
from tests.support.fakes.otlp import FakeCollector, metric_points


def _command_statuses(collector: FakeCollector) -> list[str]:
    points = metric_points(collector.payloads(OtlpSignal.METRICS), COMMAND_TOTAL.name)
    return [str(labels["status"]) for labels, _val in points]


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr", "expected_status"),
    [
        (8, json.dumps([{"state": "PENDING"}]), "", "verdict"),
        (1, json.dumps([{"state": "FAILURE"}]), "", "verdict"),
        (1, "ci\tfail\t10s\thttps://example.com\n", "", "verdict"),
        (1, "", "no checks reported on the 'feat/demo' branch\n", "verdict"),
        (2, "", "unknown flag: --bad\n", "error"),
        (1, "", "HTTP 401: Bad credentials\n", "error"),
        (1, "[]\n", "error reading checks\n", "error"),
        (1, "[invalid\n", "broken json\n", "error"),
    ],
    ids=[
        "pending-exit-8",
        "failed-check-rows",
        "jq-plain-row-output",
        "no-checks-reported",
        "usage-error-exit-2",
        "auth-error-no-rows",
        "empty-json-array-error",
        "truncated-json-error",
    ],
)
def test_gh_pr_checks_passthrough_classifies_verdict_vs_error(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    stdout: str,
    stderr: str,
    expected_status: str,
) -> None:
    """`devops gh pr checks --json` records `verdict` for check outcomes and `error` for read failures."""
    monkeypatch.setattr("devops_cli.commands.pr._require_gh_cli", lambda: None)
    monkeypatch.setattr(
        "devops_cli.commands.pr.run_gh",
        lambda cmd, **_kwargs: subprocess.CompletedProcess(cmd, returncode, stdout, stderr),
    )

    result = cli("gh", "pr", "checks", "1", "--json", "state")

    assert result.exit_code == returncode
    assert _command_statuses(otlp) == [expected_status]
    if expected_status == "error":
        assert stderr.strip() in result.output


def test_gh_pr_checks_table_path_keeps_verdict_status(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops gh pr checks 1` table path records `status="verdict"` for a failed check."""
    payload = json.dumps(
        [{"name": "ci", "state": "FAILURE", "bucket": "fail", "workflow": "CI", "link": ""}]
    )
    monkeypatch.setattr("devops_cli.commands.pr._require_gh_cli", lambda: None)
    monkeypatch.setattr(
        "devops_cli.commands.pr.run_gh",
        lambda cmd, **_kwargs: subprocess.CompletedProcess(cmd, 0, payload, ""),
    )

    result = cli("gh", "pr", "checks", "1")

    assert result.exit_code == 1
    assert _command_statuses(otlp) == ["verdict"]


def test_pr_check_readiness_not_ready_records_verdict(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops pr check-readiness` with a real blocker (pending check) records `status="verdict"`."""
    monkeypatch.setattr(
        "devops_cli.commands.pr._resolve_readiness_target", lambda _r, _n: ("example", "app", 335)
    )
    monkeypatch.setattr(
        "devops_cli.commands.pr.fetch_pr_details",
        lambda *_a, **_kw: {"number": 335, "state": "open", "draft": False},
    )
    monkeypatch.setattr("devops_cli.commands.pr._check_pr_terminal_state", lambda *_a: False)
    monkeypatch.setattr(
        "devops_cli.commands.pr.assess_merge_readiness",
        lambda *_a, **_kw: MergeReadiness(
            blocking=(Blocker(BlockerKind.CHECKS_PENDING, "Required check ci is pending."),)
        ),
    )
    monkeypatch.setattr(
        "devops_cli.roadmap.implement.implement_pull.read_draft",
        lambda *_a, **_kw: object(),
    )
    from devops_cli.roadmap.implement.implement_pull import Answer

    monkeypatch.setattr(
        "devops_cli.roadmap.implement.implement_pull.draft_readiness",
        lambda _draft: SimpleNamespace(answer=Answer.READY, reason="ok"),
    )

    result = cli("pr", "check-readiness", "335")

    assert result.exit_code == 1
    assert _command_statuses(otlp) == ["verdict"]


@pytest.mark.parametrize(
    ("kind", "draft_raises"),
    [
        (BlockerKind.CHECKS_UNREAD, False),
        (BlockerKind.THREADS_UNREAD, False),
        (None, True),
    ],
    ids=["checks-unread", "threads-unread", "readiness-unread"],
)
def test_pr_check_readiness_read_failure_only_stays_error(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
    kind: BlockerKind | None,
    draft_raises: bool,
) -> None:
    """`devops pr check-readiness` stays `status="error"` when every blocker is a failed read."""
    monkeypatch.setattr(
        "devops_cli.commands.pr._resolve_readiness_target", lambda _r, _n: ("example", "app", 335)
    )
    monkeypatch.setattr(
        "devops_cli.commands.pr.fetch_pr_details",
        lambda *_a, **_kw: {"number": 335, "state": "open", "draft": False},
    )
    monkeypatch.setattr("devops_cli.commands.pr._check_pr_terminal_state", lambda *_a: False)
    blocking = (Blocker(kind, "read failed"),) if kind is not None else ()
    monkeypatch.setattr(
        "devops_cli.commands.pr.assess_merge_readiness",
        lambda *_a, **_kw: MergeReadiness(blocking=blocking),
    )
    if draft_raises:
        monkeypatch.setattr(
            "devops_cli.roadmap.implement.implement_pull.read_draft",
            lambda *_a, **_kw: (_ for _ in ()).throw(GitHubOperationError("draft read failed")),
        )
    else:
        from devops_cli.roadmap.implement.implement_pull import Answer

        monkeypatch.setattr(
            "devops_cli.roadmap.implement.implement_pull.read_draft",
            lambda *_a, **_kw: object(),
        )
        monkeypatch.setattr(
            "devops_cli.roadmap.implement.implement_pull.draft_readiness",
            lambda _draft: SimpleNamespace(answer=Answer.READY, reason="ok"),
        )

    result = cli("pr", "check-readiness", "335")

    assert result.exit_code == 1
    assert _command_statuses(otlp) == ["error"]


def test_pr_check_readiness_pr_fetch_failure_stays_error(
    cli: Callable[..., Any],
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops pr check-readiness` records `status="error"` when fetching PR details raises."""
    monkeypatch.setattr(
        "devops_cli.commands.pr._resolve_readiness_target", lambda _r, _n: ("example", "app", 335)
    )
    monkeypatch.setattr(
        "devops_cli.commands.pr.fetch_pr_details",
        lambda *_a, **_kw: (_ for _ in ()).throw(GitHubOperationError("cannot read PR")),
    )

    result = cli("pr", "check-readiness", "335")

    assert result.exit_code == 1
    assert _command_statuses(otlp) == ["error"]
    assert "cannot read PR" in result.output
