"""CLI command tests for `devops roadmap eval resolve` (#8283)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

pytestmark = pytest.mark.live("git")

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def test_eval_resolve_dry_run_makes_no_writes(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))

    result = cli("roadmap", "eval", "resolve", "--dry-run")

    assert result.exit_code == 0
    assert "87" in result.output
    assert not (tmp_path / "data" / "roadmap_eval" / "resolve" / "gold_score.json").exists()


# Reads checkout git tracking (not available in mutmut mutants/).
@pytest.mark.mutation_skip
def test_eval_resolve_replay_writes_score_and_passes(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from devops_cli.roadmap.resolve_measure import GoldScore, gold_score_path

    monkeypatch.setenv("DEVOPS_CLI_USER_DATA_ROOT", str(tmp_path / "data"))

    result = cli("roadmap", "eval", "resolve", "--replay")

    assert result.exit_code == 0
    assert "58/58" in result.output or "58 of 58" in result.output
    score_file = gold_score_path()
    assert score_file.is_file()
    written = GoldScore.model_validate_json(score_file.read_text(encoding="utf-8"))
    assert written.matched == 58
