"""Kilo CLI stage engine adapter behind the prepared phase contract (#7269)."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_AGENT_REFUSED_ENV,
    CONST_ROADMAP_PHASE_OUTCOME_FILE,
    CONST_ROADMAP_PHASE_SUMMARY_FILE,
    CONST_ROADMAP_STAGE_PLAN_PATCH_FILE,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import reset_process_runner
from devops_cli.exceptions import RoadmapStageError
from devops_cli.github.request_scope import request_scope
from devops_cli.roadmap.attempt_kill import AttemptKilled, sigterm_raises
from devops_cli.roadmap.phases.files import AgentSummary, RunFolders
from devops_cli.roadmap.stage.stage_engine_kilo import (
    KiloRunMetrics,
    _gateway_endpoint,
    run_kilo_stage_agent,
)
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
    from devops_cli.ai.spend.ledger import SpendLedger
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.otlp import FakeCollector
    from tests.support.fakes.process import ProcessFake

pytestmark = [pytest.mark.usefixtures("keyring_store", "stage_pre_commit"), pytest.mark.live("git")]

CHANGE = "1-the-job-drops-a-comment"
ROOT = f"openspec/changes/{CHANGE}"

# The standard output of kilo 7.8.40 (`kilo run --auto --pure --format json`) against a local
# OpenAI-compatible server that reports, for each of 2 replies, 1000 prompt tokens (800 of them
# from the cache) and 45 completion tokens (5 of them reasoning). Capture it again after a kilo
# upgrade: the shape of its events is not under the control of this repository (#10321).
KILO_SAMPLE: Final[str] = (
    Path(__file__).parents[2] / "fixtures" / "kilo" / "run-json-7.8.40.jsonl"
).read_text(encoding="utf-8")
# The ledger columns of one Kilo reply of the sample.
SAMPLE_ROW: Final[dict[str, Any]] = {
    "provider": "gateway",
    "stage": "stage",
    "request_type": "agent_run",
    "call_path": "kilo_cli",
    "prompt_tokens": 1000,
    "completion_tokens": 45,
    "cache_read_tokens": 800,
    "cache_write_tokens": 0,
    "reasoning_tokens": 5,
}


def _spend_rows(ledger: SpendLedger) -> list[dict[str, Any]]:
    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM ai_spend_records ORDER BY id").fetchall()
    return [dict(row) for row in rows]


@pytest.fixture(autouse=True)
def _fake_github(github_api: GitHubApiFake) -> None:
    import time

    from devops_cli.github.rate_limiter import get_github_rate_limiter

    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )


@pytest.fixture
def gateway_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider of the cluster config, under which the stage task sends to the gateway."""
    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "test-model-key")
    monkeypatch.setenv("DEVOPS_CLI_AI_PROVIDER", "gateway")
    monkeypatch.setenv("DEVOPS_CLI_AI_GATEWAY_URL", "http://example.com:4000/v1")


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


@pytest.mark.usefixtures("gateway_provider")
def test_kilo_engine_writes_patch_summary_and_outcome(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Kilo adapter runs via `run_subprocess` edits the clone, and phase writes all 3 out files."""
    recorded: list[ProcessCall] = []
    process_fake.answer("kilo", _fake_kilo_side_effect(recorded, stdout=KILO_SAMPLE))
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)

    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders)

    assert len(recorded) == 1
    call = recorded[0]
    assert call.argv[:6] == ("kilo", "run", "--auto", "--pure", "--format", "json")
    assert call.env is not None
    assert "KILO_CONFIG_CONTENT" in call.env
    # A subagent's model calls print no `step_finish` event, so they would cost and leave no record.
    assert json.loads(call.env["KILO_CONFIG_CONTENT"])["permission"] == {"task": "deny"}
    assert "GH_TOKEN" not in call.env
    assert "GITHUB_TOKEN" not in call.env
    assert outcome is not None
    assert outcome.end is StageEnd.ENDED
    assert (outcome.requests, outcome.tool_calls, outcome.input_tokens, outcome.output_tokens) == (
        2,
        1,
        2000,
        90,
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
    assert summary.counts["input_tokens"] == 2000


@pytest.mark.usefixtures("gateway_provider")
def test_kilo_engine_maps_spend_limit_and_provider_errors(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP 402/spend-limit maps to `spend_limit`; other nonzero exits map to `provider` (#7269)."""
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


@pytest.mark.usefixtures("gateway_provider")
@pytest.mark.parametrize("returncode", [0, 1])
def test_kilo_stage_records_gateway_spend_for_each_step(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    spend_ledger: SpendLedger,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
) -> None:
    """Each `step_finish` event of a real Kilo run adds one spend record, also when the run exits
    nonzero. The prompt holds the cached tokens and the completion the reasoning tokens, which
    Kilo counts apart (#10289)."""
    process_fake.answer(
        "kilo",
        _fake_kilo_side_effect([], returncode=returncode, stdout=KILO_SAMPLE),
    )
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)

    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders)

    rows = _spend_rows(spend_ledger)
    assert [{key: row[key] for key in SAMPLE_ROW} for row in rows] == [SAMPLE_ROW, SAMPLE_ROW]
    model = load_settings().ai.for_task("stage").model
    assert {(row["model"], row["server"]) for row in rows} == {(model, "example.com:4000")}
    assert outcome is not None
    assert outcome.end is (StageEnd.ENDED if returncode == 0 else StageEnd.PROVIDER)


@pytest.mark.usefixtures("gateway_provider")
def test_kilo_stage_spend_emits_spend_counter(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    spend_ledger: SpendLedger,
    otlp: FakeCollector,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Kilo spend reaches the counter that the coverage alert sums, with the stage row."""
    process_fake.answer("kilo", _fake_kilo_side_effect([], stdout=KILO_SAMPLE))
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)

    with pytest.MonkeyPatch.context() as patch, request_scope(row="stage"):
        fail_the_github_lookup(patch)
        run_stage_agent(folders)

    points = otlp.points("devops_cli_ai_spend_usd_total")
    assert {(labels["provider"], labels["row"]) for labels, _ in points} == {("gateway", "stage")}
    requests = otlp.points("devops_cli_ai_requests_total")
    assert {labels["call_path"] for labels, _ in requests} == {"kilo_cli"}


@pytest.mark.usefixtures("gateway_provider")
def test_kilo_stopped_run_records_step_spend(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    spend_ledger: SpendLedger,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The steps that a run wrote before the deadline stopped it were billed, so they count."""
    # The lines up to the first `step_finish`, as the bytes that the runner holds at the stop.
    written = "".join(KILO_SAMPLE.splitlines(keepends=True)[:3]).encode()
    process_fake.answer(
        "kilo",
        ProcessAnswer(side_effect=subprocess.TimeoutExpired(["kilo"], 1.0, output=written)),
    )
    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)

    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders)

    rows = _spend_rows(spend_ledger)
    assert [{key: row[key] for key in SAMPLE_ROW} for row in rows] == [SAMPLE_ROW]
    assert outcome is not None
    assert outcome.end is StageEnd.TIMEOUT
    assert (outcome.requests, outcome.tool_calls, outcome.input_tokens, outcome.output_tokens) == (
        1,
        1,
        1000,
        45,
    )


@pytest.mark.usefixtures("gateway_provider")
@pytest.mark.process_table
@pytest.mark.real_sleep
@pytest.mark.live("sh")
def test_kilo_sigterm_stop_records_step_spend(
    spend_ledger: SpendLedger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The steps that a run wrote before a SIGTERM stopped it were billed, so they count (#10355).
    The child is a real process, because the process runner holds its output at the stop. The
    stand-in for kilo has the name of a program that a test may start."""
    written = tmp_path / "written.jsonl"
    written.write_text("".join(KILO_SAMPLE.splitlines(keepends=True)[:3]), encoding="utf-8")
    kilo = tmp_path / "bin" / "sh"
    kilo.parent.mkdir()
    # The wait before the signal lets the runner record its child.
    kilo.write_text(
        f"#!/bin/sh\ncat '{written}'\nsleep 0.2\nkill -TERM $PPID\nexec sleep 30\n",
        encoding="utf-8",
    )
    kilo.chmod(0o755)
    monkeypatch.setattr("devops_cli.roadmap.stage.stage_engine_kilo._KILO_BIN", str(kilo))
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path)}
    # The marks of this file install the fake runner, and this test needs the real one.
    reset_process_runner()

    with pytest.raises(AttemptKilled) as killed, sigterm_raises():
        run_kilo_stage_agent(
            tmp_path,
            env=env,
            prompt="Plan the item.",
            deadline=datetime.now(UTC) + timedelta(seconds=60),
            settings=load_settings(),
        )

    rows = _spend_rows(spend_ledger)
    assert [{key: row[key] for key in SAMPLE_ROW} for row in rows] == [SAMPLE_ROW]
    assert killed.value.exit_status == 143


@pytest.fixture
def tagged_ollama_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """A provider that adds no pydantic-ai prefix to a model name, and a model with a tag."""
    monkeypatch.setenv("DEVOPS_CLI_AI_PROVIDER", "ollama")
    monkeypatch.setenv("DEVOPS_CLI_AI_MODEL", "qwen3.8:27b")


@pytest.mark.usefixtures("tagged_ollama_model")
def test_kilo_endpoint_keeps_a_model_tag() -> None:
    """The text before the colon of a tagged name is no provider prefix (#10341)."""
    model_id, base_url, _ = _gateway_endpoint(load_settings())

    assert (model_id, base_url) == ("qwen3.8:27b", None)


@pytest.mark.usefixtures("gateway_provider")
def test_kilo_endpoint_removes_the_provider_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gateway resolves `openai-chat:<model>`; Kilo gets the model, tag and all."""
    monkeypatch.setenv("DEVOPS_CLI_AI_MODEL", "qwen3.8:27b")

    model_id, base_url, _ = _gateway_endpoint(load_settings())

    assert (model_id, base_url) == ("qwen3.8:27b", "http://example.com:4000/v1")


@pytest.mark.usefixtures("tagged_ollama_model")
def test_kilo_starts_no_run_with_no_gateway_url(
    process_fake: ProcessFake, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no gateway URL, Kilo would call no gateway, so the engine starts no child."""
    recorded: list[ProcessCall] = []
    process_fake.answer("kilo", _fake_kilo_side_effect(recorded, write_change=False))

    result = run_kilo_stage_agent(
        tmp_path,
        env={},
        prompt="Plan the item.",
        deadline=datetime.now(UTC) + timedelta(seconds=60),
        settings=load_settings(),
    )

    assert (result, recorded) == (KiloRunMetrics(end=StageEnd.SETUP), [])
    assert "ConfigurationError" in "".join(capsys.readouterr())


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


@pytest.mark.usefixtures("gateway_provider")
def test_a_kilo_run_hands_over_its_brain_proposals(
    stage_repo: StageRepo,
    process_fake: ProcessFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The task of a Kilo run names the proposals file, and the wrapper takes it as it takes that of
    a Coder run (#9695)."""
    lesson = json.dumps(
        {"topic": "check:docs", "title": "The docs check", "body": "It needs the index."}
    )
    calls: list[ProcessCall] = []

    def run_kilo(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        calls.append(call)
        args = list(call.argv)
        clone = Path(args[args.index("--dir") + 1])
        (clone / ROOT / "design.md").write_text("# Design\n\nBy Kilo.\n", encoding="utf-8")
        (clone / ".brain").mkdir()
        (clone / ".brain" / "proposals.jsonl").write_text(f"{lesson}\n", encoding="utf-8")
        return subprocess.CompletedProcess(args, 0, stdout=KILO_SAMPLE, stderr="")

    folders = _prepare_kilo(tmp_path, stage_repo, monkeypatch)
    fail_the_github_lookup(monkeypatch)
    process_fake.answer("kilo", ProcessAnswer(side_effect=run_kilo))

    outcome = run_stage_agent(folders)

    assert outcome is not None
    assert outcome.brain_dropped == 0
    task = " ".join(calls[0].argv) + str(calls[0].stdin or "")
    assert ".brain/proposals.jsonl" in task
    assert (folders.out / "brain-proposals.jsonl").read_text(encoding="utf-8") == f"{lesson}\n"
    assert not (folders.work / "model-clone" / ".brain").exists()
    patch = (folders.out / CONST_ROADMAP_STAGE_PLAN_PATCH_FILE).read_text(encoding="utf-8")
    assert ("design.md" in patch, ".brain" in patch) == (True, False)
