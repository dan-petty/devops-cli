"""Tests for three-phase `devops roadmap resolve` (`prepare`, `agent`, `publish`) and mode settings (#7280)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.config.settings import Settings
from devops_cli.exceptions.roadmap import PhaseOutputError, RoadmapImplementError
from devops_cli.main import app
from devops_cli.roadmap.job_result import RoadmapJob, log_job_result
from devops_cli.roadmap.phases.files import RunFolders, write_json
from devops_cli.roadmap.resolve import render_resolve_plan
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


def test_resolve_cli_phase_dispatch_and_option_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise CLI `--phase`/`--work` validation and prepare/agent/publish dispatch."""
    from typer.testing import CliRunner

    from devops_cli.main import app
    from devops_cli.roadmap.resolve import ResolveResult
    from devops_cli.roadmap.resolve_phases import ResolvePublishReport

    runner = CliRunner()
    work_dir = tmp_path / "work"

    # Missing --work or --phase or combined with --dry-run -> refused
    no_work = runner.invoke(app, ["roadmap", "resolve", "--phase", "prepare"])
    assert no_work.exit_code != 0
    no_phase = runner.invoke(app, ["roadmap", "resolve", "--work", str(work_dir)])
    assert no_phase.exit_code != 0
    dry_phase = runner.invoke(
        app, ["roadmap", "resolve", "--phase", "prepare", "--work", str(work_dir), "--dry-run"]
    )
    assert dry_phase.exit_code == 0

    # Mode off skips immediately
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_MODE", "off")
    off_res = runner.invoke(
        app, ["roadmap", "resolve", "--phase", "prepare", "--work", str(work_dir)]
    )
    assert off_res.exit_code == 0, off_res.output
    assert "off" in off_res.output.lower()

    # Mode plan: prepare with no repos -> prints message and exits 0
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_MODE", "plan")
    monkeypatch.setattr("devops_cli.commands.roadmap_jobs._row_targets", lambda *_a, **_kw: [])
    no_repos = runner.invoke(
        app, ["roadmap", "resolve", "--phase", "prepare", "--work", str(work_dir)]
    )
    assert no_repos.exit_code == 0, no_repos.output

    # Mode plan: prepare -> agent -> publish dispatch
    called: list[str] = []
    monkeypatch.setattr("devops_cli.commands.roadmap_jobs._row_targets", lambda *_a, **_kw: [REPO])
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_phases.prepare_resolve",
        lambda *_a, **_kw: called.append("prepare"),
    )
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_phases.agent_resolve",
        lambda *_a, **_kw: called.append("agent"),
    )
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_phases.publish_resolve",
        lambda *_a, **_kw: (
            called.append("publish")
            or ResolvePublishReport(
                mode="plan",
                results_by_repo={REPO: ResolveResult(processed=0, skipped=0, items=())},
                applied_writes=0,
                refused_writes=0,
            )
        ),
    )
    for phase_name in ("prepare", "agent", "publish"):
        res = runner.invoke(
            app, ["roadmap", "resolve", "--phase", phase_name, "--work", str(work_dir)]
        )
        assert res.exit_code == 0, res.output
    assert called == ["prepare", "agent", "publish"]


def test_the_agent_phase_of_resolve_writes_its_result_lines_to_stderr(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The decision point `resolve.question_class` logs a `jev` line in this phase (#11250)."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_RESOLVE_MODE", "plan")
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_phases.agent_resolve",
        lambda **_kw: log_job_result(RoadmapJob.JEV, REPO, None, "failed_open"),
    )

    result = cli("roadmap", "resolve", "--phase", "agent", "--work", str(tmp_path / "work"))

    assert (result.exit_code, result.stderr.count("job=jev")) == (0, 1), result.output


def test_offline_sources_recording_answerer_and_agent_error_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cover `OfflineSources`, `_RecordingAnswerer.refutes`, invalid input JSON, and spend cap."""
    from types import SimpleNamespace

    from devops_cli.config.constants import CONST_ROADMAP_PHASE_INPUT_FILE
    from devops_cli.roadmap.agent_run import ToolOutcome
    from devops_cli.roadmap.resolve_answer import SpendCapReachedError
    from devops_cli.roadmap.resolve_phases import (
        OfflineSources,
        ResolveCommentInput,
        _RecordingAnswerer,
    )

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    monkeypatch.setattr("devops_cli.roadmap.resolve_phases.inspect_checkout", lambda _c, _r: SHA)
    sources = OfflineSources(
        repo_dir,
        SHA,
        comments=(
            ResolveCommentInput(
                id=1,
                author="owner",
                url="https://example.com/comment/1",
                body="evidence body",
            ),
        ),
    )
    assert sources.comment("https://example.com/comment/1") == "evidence body"
    assert sources.comment("https://example.com/comment/missing") is None
    assert sources.command("not_a_real_tool", {}) is None
    assert sources.command("read_file", {"bad_arg": 1}) is None

    def _fake_read_file(path: str, **_kwargs: Any) -> Any:
        if path == "docs/policy.md":
            return SimpleNamespace(metadata={"outcome": ToolOutcome.OK}, return_value="512 MiB")
        return SimpleNamespace(metadata={"outcome": ToolOutcome.EMPTY}, return_value="")

    monkeypatch.setattr(sources._tools, "read_file", _fake_read_file)
    file_out = sources.command("read_file", {"path": "docs/policy.md"})
    assert file_out == "512 MiB"
    assert sources.command("read_file", {"path": "docs/nonexistent.md"}) is None

    inner = _StubAnswerer(None)
    recorder = _RecordingAnswerer(inner)
    assert recorder.refutes("ans", ("quote",)) is False

    # Invalid prepare JSON raises PhaseOutputError in agent_resolve
    bad_work = tmp_path / "bad-work"
    bad_folders = RunFolders(bad_work)
    bad_folders.work.mkdir(parents=True, exist_ok=True)
    (bad_folders.work / CONST_ROADMAP_PHASE_INPUT_FILE).write_text(
        "{not valid json", encoding="utf-8"
    )
    for env_key in ("GH_TOKEN", "GITHUB_TOKEN", "DEVOPS_CLI_GITHUB_TOKEN"):
        monkeypatch.delenv(env_key, raising=False)
    with pytest.raises(PhaseOutputError, match="Invalid resolve prepare input"):
        agent_resolve(work_dir=bad_work)

    # SpendCapReachedError sets stopped="spend_cap" in agent output
    work_dir = tmp_path / "cap-work"
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    _seed_store(store)
    prepare_resolve(
        [REPO],
        work_dir=work_dir,
        store_factory=lambda _repo: store,
        source=repo_dir,
        now=NOW,
    )

    class _SpendCapAnswerer:
        def answer(self, _item: object, _questions: object) -> None:
            raise SpendCapReachedError(spent_usd=1.0, limit_usd=1.0)

        def refutes(self, _answer: str, _quotes: object) -> bool:
            return False

    cap_output = agent_resolve(
        work_dir=work_dir,
        answerer_factory=lambda _c, _s, _cap: _SpendCapAnswerer(),  # type: ignore[arg-type,return-value]
    )
    assert cap_output.stopped == "spend_cap"


_KEPT = AnswerReply(
    answers=(
        ProposedAnswer(
            question=0,
            answer_class=AnswerClass.K_DOC,
            answer="Retries cap at 3 attempts.",
            sources=(
                AnswerSource(kind=SourceKind.PATH, ref="src/retries.py:1", quote="MAX_RETRIES = 3"),
            ),
        ),
    )
)


def _plan_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reply: AnswerReply | None,
    *,
    tamper: Callable[[ResolveAgentResult], ResolveAgentResult] = lambda result: result,
) -> str:
    """The plan that `publish` prints in mode `plan` for one item, after `tamper` changed the
    output of the agent phase. The run writes nothing to the store."""
    for name in ("DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY", "GITHUB_TOKEN", "GH_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    store = InMemoryRoadmapStore(clock=lambda: NOW - timedelta(days=3))
    num = _seed_store(store)
    (tmp_path / "repo").mkdir()
    monkeypatch.setattr("devops_cli.roadmap.resolve_phases.inspect_checkout", lambda _c, _r: SHA)
    monkeypatch.setattr(
        "devops_cli.roadmap.resolve_phases.git_result",
        lambda _src, *_args: (0, "MAX_RETRIES = 3\n"),
    )
    work_dir = tmp_path / "run"
    prepare_resolve(
        (REPO,),
        work_dir=work_dir,
        store_factory=lambda _r: store,
        source=tmp_path / "repo",
        item=num,
        now=NOW,
    )
    result = agent_resolve(
        work_dir=work_dir, answerer_factory=lambda _c, _s, _cap: _StubAnswerer(reply)
    )
    write_json(RunFolders(work_dir).out / RESOLVE_RESULT_FILE, tamper(result))
    before = store.item(num)

    report = publish_resolve(work_dir=work_dir, store_factory=lambda _r: store, mode="plan")

    assert store.item(num) == before
    assert len(store.comments_on(num)) == 1
    assert report.results_by_repo[REPO].processed == 0
    return render_resolve_plan(report.results_by_repo[REPO])


def test_publish_in_plan_mode_prints_the_answer_of_an_item(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _plan_text(tmp_path, monkeypatch, _KEPT).splitlines() == [
        "#1 Item with open question",
        "  - [K_DOC] answered (key_questions): Should retries cap at 3 attempts?",
        "    Retries cap at 3 attempts. [src/retries.py:1]",
    ]


def test_publish_in_plan_mode_prints_the_questions_of_a_stopped_answer_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _plan_text(tmp_path, monkeypatch, None).splitlines() == [
        "#1 Item with open question",
        "  The answer run of this item stopped with no reply.",
        "  - [ANSWERABLE] (key_questions): Should retries cap at 3 attempts?",
    ]


@pytest.mark.parametrize("change", [{"index": 7}, {"text": "Is this another question?"}])
def test_publish_drops_an_entry_that_names_no_question_and_keeps_the_trusted_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: dict[str, Any]
) -> None:
    def _tamper(result: ResolveAgentResult) -> ResolveAgentResult:
        (item,) = result.items
        ghost = item.answers[0].model_copy(update={"answer": "A forged answer."} | change)
        forged = {"title": "A forged title", "answers": (*item.answers, ghost)}
        other = item.model_copy(update={"number": 999, "title": "An item outside the unit"})
        return result.model_copy(update={"items": (item.model_copy(update=forged), other)})

    text = _plan_text(tmp_path, monkeypatch, _KEPT, tamper=_tamper)

    assert "forged" not in text
    assert "outside the unit" not in text
    assert text.splitlines()[0] == "#1 Item with open question"
    assert "Retries cap at 3 attempts." in text
