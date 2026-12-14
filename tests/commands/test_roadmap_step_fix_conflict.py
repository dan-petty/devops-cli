"""Tests for `devops roadmap step fix-conflict` CLI command (#5019)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]


def test_fix_conflict_help(cli: Cli) -> None:
    result = cli("roadmap", "step", "fix-conflict", "--help")
    assert result.exit_code == 0
    assert "--pull" in result.output
    assert "--confirm" in result.output


def test_fix_conflict_missing_pull(cli: Cli) -> None:
    result = cli("roadmap", "step", "fix-conflict", "--repo", "example/project")
    assert result.exit_code == 1
    assert "Pass --pull" in result.output


def test_fix_conflict_invalid_repo(cli: Cli) -> None:
    result = cli("roadmap", "step", "fix-conflict", "--repo", "invalid", "--pull", "42")
    assert result.exit_code == 1
    assert "Cannot resolve the repository" in result.output


def test_fix_conflict_dry_run(cli: Cli) -> None:
    result = cli(
        "roadmap", "step", "fix-conflict", "--repo", "example/project", "--pull", "42", "--dry-run"
    )
    assert result.exit_code == 0


def test_confirm_outside_a_runner_job_runs_no_step(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tier 1 runs code of the pull request, so `--confirm` runs only in a runner Job. On a
    workstation the command stops before the step, with the error that names the runner. The
    process is unreadable first; the spies replace the kernel calls, which would change the test
    run."""
    from devops_cli.core import process_hardening
    from devops_cli.roadmap.steps import fix_conflict

    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: None)
    seen: list[str] = []
    monkeypatch.setattr(fix_conflict, "run_fix_conflict", lambda *_, **__: seen.append("step"))

    result = cli(
        "roadmap", "step", "fix-conflict", "--repo", "example/project", "--pull", "42", "--confirm"
    )

    assert (result.exit_code, seen) == (1, [])
    assert "runner" in result.output


def test_confirmed_fix_conflict_in_runner_without_phase_exits_2(
    cli: Cli,
    config: Any,
) -> None:
    """In a runner, `--confirm` without `--phase` exits 2 with a parser usage error (#8540)."""
    config(roadmap={"implement": {"in_runner": True}})

    result = cli(
        "roadmap",
        "step",
        "fix-conflict",
        "--repo",
        "example/project",
        "--pull",
        "42",
        "--confirm",
    )

    assert result.exit_code == 2
    assert "--phase" in result.output


def test_fix_conflict_rejects_phase_all_with_usage_error(cli: Cli) -> None:
    """`--phase all` exits 2 and names `prepare`, `agent` and `publish` (#8540)."""
    result = cli(
        "roadmap",
        "step",
        "fix-conflict",
        "--repo",
        "example/project",
        "--pull",
        "42",
        "--confirm",
        "--phase",
        "all",
    )

    assert result.exit_code == 2
    assert "prepare" in result.output
    assert "agent" in result.output
    assert "publish" in result.output


@pytest.mark.parametrize(
    ("phase", "runs", "runner"),
    [
        ("prepare", "prepare_phase", "runner"),
        ("agent", "agent_phase", "agent runner"),
        ("publish", "publish_phase", "runner"),
    ],
)
def test_each_confirmed_phase_makes_its_process_unreadable_before_the_phase(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    phase: str,
    runs: str,
    runner: str,
) -> None:
    """Each phase of a confirmed round clears its dumpable flag first. The agent phase checks that
    it holds no App key, and the other phases that they act as the App, as the phases of
    fix-checks do (#6703)."""
    from devops_cli.core import process_hardening
    from devops_cli.roadmap.phases import guard
    from devops_cli.roadmap.steps import fix_conflict_phases

    seen: list[str] = []
    monkeypatch.setattr(guard, "require_runner", lambda _repo: seen.append("runner"))
    monkeypatch.setattr(guard, "require_agent_runner", lambda: seen.append("agent runner"))
    monkeypatch.setattr(
        process_hardening, "deny_environment_reads", lambda: seen.append("unreadable")
    )
    monkeypatch.setattr(fix_conflict_phases, runs, lambda *_, **__: seen.append("phase"))

    result = cli(
        "roadmap",
        "step",
        "fix-conflict",
        "--repo",
        "example/project",
        "--pull",
        "42",
        "--confirm",
        "--phase",
        phase,
        "--work",
        str(tmp_path),
    )

    assert result.exit_code == 0, result.output
    assert seen == ["unreadable", runner, "phase"]


@pytest.mark.parametrize("phase", ["agent", "publish"])
def test_a_phase_of_a_confirmed_round_needs_a_run_folder(cli: Cli, phase: str) -> None:
    result = cli(
        "roadmap",
        "step",
        "fix-conflict",
        "--repo",
        "example/project",
        "--pull",
        "42",
        "--phase",
        phase,
        "--confirm",
    )

    assert result.exit_code == 1
    assert "--work" in result.output


def test_fix_conflict_command_error_writes_json_log_line(
    cli: Cli, roadmap_store: InMemoryRoadmapStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unhandled error of `fix-conflict` logs as JSON to stderr with level and time (#8573)."""
    import json

    from devops_cli.exceptions import DevOpsCLIError
    from devops_cli.roadmap.steps import fix_conflict

    def boom(*_: Any, **__: Any) -> Any:
        raise DevOpsCLIError("GitHub unavailable")

    monkeypatch.setattr(fix_conflict, "run_fix_conflict", boom)

    result = cli("roadmap", "step", "fix-conflict", "--repo", "example/project", "--pull", "42")

    assert result.exit_code == 1
    records = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
    assert any(
        r["level"] == "ERROR"
        and bool(r["time"])
        and "Could not fix conflicts on PR #42" in r["message"]
        for r in records
    )
