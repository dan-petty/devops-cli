"""CLI command tests for `devops roadmap brain` (`daily`, `repair`, `consolidate`, `evaluate`) (#4687)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.config.constants import CONST_EXIT_TEMPFAIL

runner = CliRunner()


@pytest.mark.parametrize("subcommand", ("daily", "repair", "consolidate", "evaluate"))
def test_brain_subcommands_parse_help(subcommand: str) -> None:
    """Each `devops roadmap brain` subcommand prints help and exits 0."""
    result = runner.invoke(roadmap_app, ["brain", subcommand, "--help"])
    assert result.exit_code == 0, result.output
    assert subcommand in result.output


def test_brain_repair_dry_run_sends_zero_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops roadmap brain repair --dry-run` sends 0 GitHub and Valkey requests."""
    from devops_cli.roadmap import brain_upkeep

    called = False

    def fail_run(*_a: Any, **_kw: Any) -> Any:
        nonlocal called
        called = True
        raise AssertionError("dry-run must not execute upkeep")

    monkeypatch.setattr(brain_upkeep, "run_repair", fail_run)
    result = runner.invoke(roadmap_app, ["brain", "repair", "--repo", "acme/widgets", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert not called
    assert "repair" in result.output.lower()


def test_brain_repair_valkey_refused_exits_75(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Valkey connection failure exits 75 (EX_TEMPFAIL) with 0 GitHub requests."""
    from valkey.exceptions import ConnectionError as ValkeyConnectionError

    from devops_cli.roadmap import brain_upkeep

    def fail_connect(*_a: Any, **_kw: Any) -> Any:
        raise ValkeyConnectionError("connection refused")

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", fail_connect)
    result = runner.invoke(roadmap_app, ["brain", "repair", "--repo", "acme/widgets", "--confirm"])
    assert result.exit_code == CONST_EXIT_TEMPFAIL


def test_brain_cli_dispatches_each_task_json_and_table(monkeypatch: pytest.MonkeyPatch) -> None:
    """`devops roadmap brain <task>` dispatches cleanly for JSON, table, and nonzero exit."""
    import json

    from devops_cli.roadmap import brain_audit, brain_upkeep

    monkeypatch.setattr(brain_upkeep, "open_brain_tiers", lambda: ("b", "d"))
    calls: list[tuple[str, str]] = []

    def _stub(task: str):
        def _inner(repo: str, *, mode: str = "plan", **_kw: Any) -> brain_audit.BrainRunResult:
            calls.append((task, mode))
            return brain_audit.BrainRunResult(task=task, mode=mode, result="ok", exit_code=0)

        return _inner

    monkeypatch.setattr(brain_upkeep, "run_daily", _stub("daily"))
    monkeypatch.setattr(brain_upkeep, "run_repair", _stub("repair"))
    monkeypatch.setattr(brain_upkeep, "run_consolidate", _stub("consolidate"))
    monkeypatch.setattr(brain_upkeep, "run_evaluate", _stub("evaluate"))

    for task in ("daily", "repair", "consolidate", "evaluate"):
        res_json = runner.invoke(
            roadmap_app,
            ["brain", task, "--repo", "acme/widgets", "--confirm", "--format", "json"],
        )
        assert res_json.exit_code == 0, res_json.output
        assert json.loads(res_json.stdout)["task"] == task

    res_table = runner.invoke(roadmap_app, ["brain", "daily", "--repo", "acme/widgets"])
    assert res_table.exit_code == 0, res_table.output
    assert "mode=plan" in res_table.output

    def _tempfail(*_a: Any, **_kw: Any) -> brain_audit.BrainRunResult:
        return brain_audit.BrainRunResult(
            task="evaluate", mode="on", result="tempfail", exit_code=CONST_EXIT_TEMPFAIL
        )

    monkeypatch.setattr(brain_upkeep, "run_evaluate", _tempfail)
    res_fail = runner.invoke(
        roadmap_app, ["brain", "evaluate", "--repo", "acme/widgets", "--confirm"]
    )
    assert res_fail.exit_code == CONST_EXIT_TEMPFAIL
