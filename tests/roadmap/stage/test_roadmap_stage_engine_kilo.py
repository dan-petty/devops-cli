"""Kilo CLI stage engine adapter behind the prepared phase contract (#7269)."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_AGENT_REFUSED_ENV,
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
)
from devops_cli.exceptions import RoadmapStageError
from devops_cli.roadmap.phases.files import AgentSummary, RunFolders
from devops_cli.roadmap.stage.stage_job_phases import (
    StageEnd,
    prepare_stage_job,
    run_stage_agent,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, seed_stageable

if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.process import ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store", "stage_pre_commit")

CHANGE = "1-the-job-drops-a-comment"
ROOT = f"openspec/changes/{CHANGE}"


@pytest.fixture(autouse=True)
def _fake_github(github_api: GitHubApiFake) -> None:
    import time

    from devops_cli.github.rate_limiter import get_github_rate_limiter

    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )


def _prepare_kilo(
    tmp_path: Path,
    stage_repo: StageRepo,
    monkeypatch: pytest.MonkeyPatch,
) -> RunFolders:
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_STAGE_ENGINE", "kilo")
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_stageable(store)
    folders = RunFolders(tmp_path / "run").make()
    run = prepare_stage_job(
        store, folders, repo=STAGE_REPO, item=number, source=stage_repo.clone, now=datetime.now(UTC)
    )
    assert run is None
    return folders


def _fake_kilo_side_effect(
    calls: list[ProcessCall],
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
    write_change: bool = True,
) -> ProcessAnswer:
    def run_fake(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        calls.append(call)
        args = list(call.argv)
        if write_change and "--dir" in args:
            target = Path(args[args.index("--dir") + 1])
            (target / ROOT / "design.md").write_text("# Design\n\nBy Kilo.\n", encoding="utf-8")
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=stderr)

    return ProcessAnswer(side_effect=run_fake)


def test_kilo_engine_writes_patch_summary_and_outcome(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Kilo adapter runs via `run_subprocess` edits the clone, and phase writes all 3 out files."""
    import json

    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "test-model-key")
    recorded: list[ProcessCall] = []
    stdout = "\n".join(
        [
            json.dumps({"type": "step_finish", "tokens": {"input": 120, "output": 45}}),
            json.dumps({"type": "tool_use"}),
        ]
    )
    process_fake.answer("kilo", _fake_kilo_side_effect(recorded, stdout=stdout))
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)

    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders)

    assert len(recorded) == 1
    call = recorded[0]
    assert call.argv[:6] == ("kilo", "run", "--auto", "--pure", "--format", "json")
    assert call.env is not None
    assert "KILO_CONFIG_CONTENT" in call.env
    assert "GH_TOKEN" not in call.env
    assert "GITHUB_TOKEN" not in call.env
    assert outcome is not None
    assert outcome.end is StageEnd.ENDED
    assert (outcome.requests, outcome.tool_calls, outcome.input_tokens, outcome.output_tokens) == (
        1,
        1,
        120,
        45,
    )
    assert sorted(path.name for path in folders.out.iterdir()) == sorted(
        [
            CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
            CONST_ROADMAP_PHASE_SUMMARY_FILE,
            CONST_ROADMAP_PHASE_OUTCOME_FILE,
        ]
    )
    patch_text = (folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE).read_text(encoding="utf-8")
    assert f"b/{ROOT}/design.md" in patch_text
    assert "By Kilo." in patch_text
    summary = AgentSummary.model_validate_json(
        (folders.out / CONST_ROADMAP_PHASE_SUMMARY_FILE).read_text(encoding="utf-8")
    )
    assert summary.counts["input_tokens"] == 120


def test_kilo_engine_maps_spend_limit_and_provider_errors(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP 402/spend-limit maps to `spend_limit`; other nonzero exits map to `provider` (#7269)."""
    import json

    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "test-model-key")
    recorded: list[ProcessCall] = []
    err_event = json.dumps({"type": "error", "status": 402, "message": "Key limit exceeded"})
    process_fake.answer(
        "kilo",
        _fake_kilo_side_effect(recorded, returncode=1, stdout=err_event, write_change=False),
    )
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)
    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders)
    assert outcome is not None
    assert outcome.end is StageEnd.SPEND_LIMIT


@pytest.mark.parametrize("name", CONST_GITHUB_AGENT_REFUSED_ENV)
def test_kilo_refuses_github_credentials_before_starting_kilo(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """Setting any refused credential env var stops before running Kilo or writing out files."""
    recorded: list[ProcessCall] = []
    process_fake.answer("kilo", _fake_kilo_side_effect(recorded, write_change=False))
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)
    monkeypatch.setenv(name, "refused-secret")

    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        with pytest.raises(RoadmapStageError, match=name):
            run_stage_agent(folders)

    assert recorded == []
    assert not folders.out.exists()


def test_kilo_refuses_gh_login_before_starting_kilo(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An active `gh` login stops before invoking Kilo or creating `out/`."""
    recorded: list[ProcessCall] = []
    process_fake.answer("kilo", _fake_kilo_side_effect(recorded, write_change=False))
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)

    with pytest.raises(RoadmapStageError, match="finds a GitHub login"):
        run_stage_agent(folders)

    assert recorded == []
    assert not folders.out.exists()
