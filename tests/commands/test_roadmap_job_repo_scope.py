"""Tests that roadmap job CLI commands set `repo_scope` for gateway headers (#4578)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.ai.client.network import gateway_caller_headers
from devops_cli.roadmap.steps.fix_checks import FixChecksReport
from devops_cli.roadmap.steps.fix_conflict import FixConflictReport, FixConflictResult
from devops_cli.roadmap.stores.store import FixChecksResult
from devops_cli.telemetry.repo_context import current_repo

if TYPE_CHECKING:
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]
_SPEND_HEADER = "x-litellm-spend-logs-metadata"


def _capture_metadata(captured: list[dict[str, str] | None]) -> None:
    raw = gateway_caller_headers().get(_SPEND_HEADER)
    captured.append(json.loads(raw) if raw is not None else None)


def test_job_commands_enter_repo_scope_and_set_gateway_metadata(
    cli: Cli,
    roadmap_store: InMemoryRoadmapStore,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`roadmap stage`, `roadmap implement`, `fix-checks`, and `fix-conflict` each enter
    `repo_scope` for `--repo` and exit cleanly afterwards."""
    from devops_cli.core import process_hardening
    from devops_cli.roadmap.implement import implement, implement_phases
    from devops_cli.roadmap.phases import guard
    from devops_cli.roadmap.stage import stage_job_phases
    from devops_cli.roadmap.steps import fix_checks, fix_conflict

    del roadmap_store
    monkeypatch.setattr(process_hardening, "deny_environment_reads", lambda: None)
    monkeypatch.setattr(guard, "require_agent_runner", lambda: None)

    captured: list[dict[str, str] | None] = []

    def fake_stage_agent(*_: Any, **__: Any) -> None:
        _capture_metadata(captured)

    def fake_implement_agent(*_: Any, **__: Any) -> None:
        _capture_metadata(captured)

    def fake_fix_checks(*_: Any, **__: Any) -> FixChecksReport:
        _capture_metadata(captured)
        return FixChecksReport("dan-petty/devops-cli", 1, FixChecksResult.PLANNED, head="1" * 40)

    def fake_fix_conflict(*_: Any, **__: Any) -> FixConflictReport:
        _capture_metadata(captured)
        return FixConflictReport("dan-petty/devops-cli", 1, FixConflictResult.NO_CONFLICT)

    def fake_plan_implement(*_: Any, **__: Any) -> Any:
        _capture_metadata(captured)
        return type("Plan", (), {"selected": (), "left_out": ()})()

    monkeypatch.setattr(stage_job_phases, "run_stage_agent", fake_stage_agent)
    monkeypatch.setattr(implement_phases, "agent_implement", fake_implement_agent)
    monkeypatch.setattr(implement, "plan_implement", fake_plan_implement)
    monkeypatch.setattr(implement, "render_implement_plan", lambda _plan: "")
    monkeypatch.setattr(fix_checks, "run_fix_checks", fake_fix_checks)
    monkeypatch.setattr(fix_conflict, "run_fix_conflict", fake_fix_conflict)
    from devops_cli.ai.client import factory
    from devops_cli.config import settings as settings_mod

    monkeypatch.setattr(factory, "get_task_model", lambda _task: None)
    monkeypatch.setattr(settings_mod, "load_settings", settings_mod.load_settings)

    work = tmp_path / "run"
    assert (
        cli(
            "roadmap",
            "stage",
            "--repo",
            "Dan-Petty/DevOps-CLI",
            "--job-item",
            "1",
            "--confirm",
            "--phase",
            "agent",
            "--work",
            str(work),
        ).exit_code
        == 0
    )
    assert (
        cli(
            "roadmap",
            "implement",
            "--repo",
            "Dan-Petty/DevOps-CLI",
            "--item",
            "1",
            "--confirm",
            "--phase",
            "agent",
            "--work",
            str(work),
        ).exit_code
        == 0
    )
    assert (
        cli(
            "roadmap", "step", "fix-checks", "--repo", "Dan-Petty/DevOps-CLI", "--pull", "1"
        ).exit_code
        == 0
    )
    assert (
        cli(
            "roadmap", "step", "fix-conflict", "--repo", "Dan-Petty/DevOps-CLI", "--pull", "1"
        ).exit_code
        == 0
    )
    assert (
        cli(
            "roadmap",
            "implement",
            "--repo",
            "Dan-Petty/DevOps-CLI",
            "--source",
            str(tmp_path),
            "--plan",
        ).exit_code
        == 0
    )

    assert captured == [{"repo": "dan-petty/devops-cli"}] * 5
    assert current_repo() is None
