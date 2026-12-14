"""Tests for three-phase `devops roadmap resolve` (`prepare`, `agent`, `publish`) and mode settings (#7280)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.config.settings import Settings
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapImplementError
from devops_cli.main import app
from devops_cli.roadmap.phases.files import RunFolders, write_json
from devops_cli.roadmap.resolve_answer import (
    AnswerClass,
    AnswerReply,
    AnswerSource,
    ProposedAnswer,
    SourceKind,
)
from devops_cli.roadmap.resolve_phases import (
    RESOLVE_RESULT_FILE,
    ResolveAgentResult,
    ResolvePrepareInput,
    ResolvePrepareState,
    ResolveRepoState,
    ResolveWriteKind,
    ResolveWriteProposal,
    agent_resolve,
    prepare_resolve,
    publish_resolve,
    resolve_effective_mode,
)
from devops_cli.roadmap.stores.store import (
    RefineRecordKey,
    ResolveRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/roadmap"
SHA = "a" * 40
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


class _StubAnswerer:
    """Deterministic `Answerer` returning a valid typed `AnswerReply`."""

    def __init__(self, reply: AnswerReply | None) -> None:
        self._reply = reply
        self.calls = 0

    def answer(self, item: Any, questions: Any) -> AnswerReply | None:
        self.calls += 1
        return self._reply

    def refutes(self, answer: str, quotes: Any) -> bool:
        return False


def _seed_store(store: InMemoryRoadmapStore) -> int:
    number = store.seed_issue(
        "Item with open question",
        body="### Key questions\n\n- Should retries cap at 3 attempts?\n",
        labels=("status/new", "priority/p2-medium"),
        author_association="OWNER",
        author_login="owner",
        updated_at=NOW - timedelta(days=5),
    )
    item = store.item(number)
    assert item is not None
    store.set_marks(item, {RefineRecordKey.NEXT_STEP: "person"})
    store.comment(number, "Let us check the default retry count.")
    return number


def test_resolve_agent_phase_refuses_github_credentials(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Agent phase stops before resolver starts when App key or GITHUB_TOKEN is present (#7280)."""
    for env_var in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GITHUB_TOKEN"):
        monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", raising=False)
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
        monkeypatch.setenv(env_var, "secret-value")

        with pytest.raises(RoadmapImplementError, match=env_var):
            agent_resolve(work_dir=tmp_path)


def test_resolve_prepare_agent_and_publish_full_cycle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prepare writes input with item/comments/SHA; agent writes valid AnswerReply; publish applies writes in mode on and writes nothing in plan."""
    monkeypatch.delenv("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)

    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    num = _seed_store(store)
    checkout = tmp_path / "repo"
    checkout.mkdir()

    monkeypatch.setattr("devops_cli.roadmap.resolve_phases.inspect_checkout", lambda _c, _r: SHA)
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_phases.git_result",
        lambda _src, *_args: (0, "MAX_RETRIES = 3\n"),
    )
    monkeypatch.setattr("devops_cli.roadmap.resolve_phases.live_run_problem", lambda: None)

    work_dir = tmp_path / "run"
    prepared = prepare_resolve(
        (REPO,),
        work_dir=work_dir,
        store_factory=lambda _r: store,
        source=checkout,
        item=num,
        limit=5,
        now=NOW,
    )

    input_path = RunFolders(work_dir).work / "input.json"
    assert input_path.is_file()
    loaded_input = ResolvePrepareInput.model_validate_json(input_path.read_text(encoding="utf-8"))
    assert loaded_input.repos[0].sha == SHA
    assert loaded_input.repos[0].items[0].number == num
    assert len(loaded_input.repos[0].items[0].comments) == 1
    assert prepared == loaded_input

    valid_reply = AnswerReply(
        answers=(
            ProposedAnswer(
                question=0,
                answer_class=AnswerClass.K_DOC,
                answer="Retries cap at 3 attempts.",
                sources=(
                    AnswerSource(
                        kind=SourceKind.PATH,
                        ref="src/retries.py:1",
                        quote="MAX_RETRIES = 3",
                    ),
                ),
            ),
        )
    )
    answerer = _StubAnswerer(valid_reply)
    agent_out = agent_resolve(
        work_dir=work_dir,
        answerer_factory=lambda _c, _s, _cap: answerer,
    )
    assert answerer.calls == 1
    result_path = RunFolders(work_dir).out / RESOLVE_RESULT_FILE
    assert result_path.is_file()
    parsed = ResolveAgentResult.model_validate_json(result_path.read_text(encoding="utf-8"))
    assert parsed.items[0].answer_reply is not None
    # Typed model from resolve_answer.py parses with no error
    AnswerReply.model_validate(parsed.items[0].answer_reply.model_dump())
    assert len(agent_out.writes) >= 2

    # Mode plan writes nothing to GitHub
    plan_report = publish_resolve(
        work_dir=work_dir,
        store_factory=lambda _r: store,
        mode="plan",
    )
    assert plan_report.applied_writes == 0
    assert len(store.comments_on(num)) == 1
    item_after_plan = store.item(num)
    assert item_after_plan is not None
    assert ResolveRecordKey.INPUT_HASH not in item_after_plan.job_record

    # Mode on applies allowed writes
    on_report = publish_resolve(
        work_dir=work_dir,
        store_factory=lambda _r: store,
        mode="on",
    )
    assert on_report.applied_writes >= 2
    assert on_report.refused_writes == 0
    assert len(store.comments_on(num)) == 2
    item_after_on = store.item(num)
    assert item_after_on is not None
    assert ResolveRecordKey.INPUT_HASH in item_after_on.job_record


def test_resolve_publish_invalid_answer_file_stops_with_validation_error(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Publish stops before applying any write and logs one validation error on malformed answer file."""
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    num = _seed_store(store)
    work_dir = tmp_path / "run"
    folders = RunFolders(work_dir).make()
    out_dir = folders.make_out()

    write_json(
        folders.state / "state.json",
        ResolvePrepareState(
            now_iso=NOW.isoformat(),
            repos=(ResolveRepoState(repo=REPO, allowed_items=(num,)),),
        ),
    )
    (out_dir / RESOLVE_RESULT_FILE).write_text('{"bad_key": 123}', encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger="devops_cli.roadmap.resolve_phases"):
        with pytest.raises(PhaseOutputError, match="Invalid resolve answer file"):
            publish_resolve(work_dir=work_dir, store_factory=lambda _r: store, mode="on")

    assert any("validation error" in rec.getMessage().lower() for rec in caplog.records)
    item = store.item(num)
    assert item is not None
    assert ResolveRecordKey.INPUT_HASH not in item.job_record


def test_resolve_publish_refuses_outside_item_undeclared_kind_and_over_cap(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Publish applies only allowed writes and logs one refusal line for each refused write (#7280)."""
    monkeypatch.setattr("devops_cli.roadmap.resolve_phases.live_run_problem", lambda: None)

    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    num = _seed_store(store)
    other = store.seed_issue("Outside unit item", body="body", labels=("status/ready",))
    work_dir = tmp_path / "run"
    folders = RunFolders(work_dir).make()
    out_dir = folders.make_out()

    write_json(
        folders.state / "state.json",
        ResolvePrepareState(
            now_iso=NOW.isoformat(),
            repos=(ResolveRepoState(repo=REPO, allowed_items=(num,)),),
        ),
    )

    crafted = ResolveAgentResult(
        writes=(
            # 1) Allowed comment on unit item
            ResolveWriteProposal(
                repo=REPO,
                item_number=num,
                kind=ResolveWriteKind.JOB_COMMENT,
                comment_body="Allowed answer comment",
                answers_hash="abc",
            ),
            # 2) Refused: item outside the unit
            ResolveWriteProposal(
                repo=REPO,
                item_number=other,
                kind=ResolveWriteKind.JOB_COMMENT,
                comment_body="Forbidden outside comment",
                answers_hash="def",
            ),
            # 3) Refused: undeclared write kind
            ResolveWriteProposal(
                repo=REPO,
                item_number=num,
                kind="close_issue",
            ),
            # 4) Refused: over cap (2nd job_comment on same item; cap is 1)
            ResolveWriteProposal(
                repo=REPO,
                item_number=num,
                kind=ResolveWriteKind.JOB_COMMENT,
                comment_body="Over-cap second comment",
                answers_hash="ghi",
            ),
        )
    )
    write_json(out_dir / RESOLVE_RESULT_FILE, crafted)

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.resolve_phases"):
        report = publish_resolve(work_dir=work_dir, store_factory=lambda _r: store, mode="on")

    assert report.applied_writes == 1
    assert report.refused_writes == 3
    refusal_lines = [
        rec.getMessage() for rec in caplog.records if "Refused resolve write" in rec.getMessage()
    ]
    assert len(refusal_lines) == 3
    assert any("outside unit" in line for line in refusal_lines)
    assert any("undeclared kind" in line for line in refusal_lines)
    assert any("over cap" in line for line in refusal_lines)
    assert len(store.comments_on(num)) == 2
    assert list(store.comments_on(other)) == []


def test_resolve_cli_modes_off_absent_plan_override_and_gold_set_gate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mode off exits 0 with no answers; absent uses plan; --plan overrides on; on enforces gold-set gate."""
    assert resolve_effective_mode(plan_only=False, settings=Settings()) == "plan"

    settings_on = Settings()
    settings_on.roadmap.resolve.mode = "on"
    assert resolve_effective_mode(plan_only=True, settings=settings_on) == "plan"

    runner = CliRunner()

    # 1) Mode off -> exits 0, answers no item
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_MODE", "off")
    off_res = runner.invoke(app, ["roadmap", "resolve", "--repo", REPO])
    assert off_res.exit_code == 0, off_res.output
    assert "off" in off_res.output.lower()

    # 2) Mode on + failing gold set -> exits 1, reports problem, makes no GitHub write
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_MODE", "on")
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_measure.live_run_problem",
        lambda: "Gold set gate failed: precision below threshold",
    )
    gate_res = runner.invoke(app, ["roadmap", "resolve", "--repo", REPO])
    assert gate_res.exit_code == 1
    assert "Gold set gate failed" in gate_res.output

    # 3) Mode on + --plan overrides to plan (bypasses gold-set gate and makes no write)
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    monkeypatch.setattr(
        "devops_cli.commands.roadmap_jobs._open_store",
        lambda _repo: (None, store),
    )
    monkeypatch.setattr(
        "devops_cli.ai.client.factory.get_task_model",
        lambda _task: object(),
    )
    plan_override = runner.invoke(app, ["roadmap", "resolve", "--repo", REPO, "--plan"])
    assert plan_override.exit_code == 0, plan_override.output
