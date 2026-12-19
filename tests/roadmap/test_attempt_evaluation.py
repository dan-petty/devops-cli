"""Optional live attempt evaluation step and cause shares (#5525)."""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError

from devops_cli.config.constants import CONST_ROADMAP_PHASE_OUTCOME_FILE
from devops_cli.config.settings import RoadmapStageConfig, load_settings
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.git import GitOperationError
from devops_cli.github.rate_limiter import get_github_rate_limiter
from devops_cli.roadmap import attempt_evaluation as eval_mod
from devops_cli.roadmap.agent_run import (
    RunTrace,
    ToolCallRecord,
    ToolErrorClass,
    ToolOutcome,
)
from devops_cli.roadmap.attempt_evaluation import (
    EVALUATION_LINE_PREFIX,
    EvaluateMode,
    PhaseFact,
    ask_decision_model,
    build_run_facts,
    evaluate_attempt,
    format_evaluation_line,
    normalize_answer,
    questions_for_job,
    should_evaluate,
)
from devops_cli.roadmap.failure import FailureClass, StepName
from devops_cli.roadmap.job_grade_report import (
    GradeWindow,
    grade_report,
    render_grade_report,
)
from devops_cli.roadmap.job_result import LINE_PREFIX, AttemptContext, RoadmapJob
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.stage.stage import (
    StageApplied,
    StageAttempt,
    StageFailure,
    StagePlan,
    log_stage_attempts,
)
from devops_cli.roadmap.stage.stage_job import (
    StageJobExit,
    finish_stage_job,
    stage_error_end,
)
from devops_cli.roadmap.stage.stage_job_phases import (
    StageEnd,
    StageOutcome,
    prepare_stage_job,
    publish_stage_job,
    run_stage_agent,
)
from devops_cli.roadmap.stores.store import ItemField, StageRecordKey
from devops_cli.server.json_logs import JsonLogFormatter
from tests.support.fakes.http import WebFake
from tests.support.fakes.loki import LokiFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.github_identity import fail_the_github_lookup
from tests.support.model_script import ModelScript, say, tool_call
from tests.support.roadmap_job_grades import (
    GRADES_REPO,
    LOKI_URL,
    SERVICE_STREAM,
    STAGE_STREAM,
)
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, seed_stageable
from tests.support.roadmap_stage_phases import hand_over, plan_files, prepare_run

pytestmark = pytest.mark.live("git")

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.support.fakes.github import GitHubApiFake

REPO = GRADES_REPO
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def test_settings_evaluate_defaults_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing_cfg = tmp_path / "missing.yaml"
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(missing_cfg))
    defaults = load_settings()
    assert defaults.roadmap.stage.evaluate == EvaluateMode.OFF
    assert defaults.roadmap.stage.evaluate_sample == 0.1
    assert defaults.roadmap.refine.evaluate == EvaluateMode.OFF
    assert defaults.roadmap.refine.evaluate_sample == 0.1

    bad_cfg = tmp_path / "bad.yaml"
    bad_cfg.write_text("roadmap:\n  stage:\n    evaluate: always\n", encoding="utf-8")
    monkeypatch.setenv("DEVOPS_CLI_CONFIG", str(bad_cfg))
    with pytest.raises(ConfigurationError, match=re.escape("roadmap.stage.evaluate")) as exc_info:
        load_settings()
    msg = str(exc_info.value)
    for accepted in ("off", "failures", "sample", "all"):
        assert accepted in msg

    with pytest.raises(ValidationError, match=re.escape("roadmap.stage.evaluate")):
        RoadmapStageConfig(evaluate="always")  # type: ignore[arg-type]


def test_build_run_facts_counts_tools_repeats_phases_context_and_findings() -> None:
    trace1 = RunTrace(
        row="plan",
        first_request_input_tokens=12000,
        tool_calls=[
            ToolCallRecord("read_file", '{"path": "a.py"}', ToolOutcome.OK, chars=200),
            ToolCallRecord("read_file", '{"path": "a.py"}', ToolOutcome.OK, chars=200),
            ToolCallRecord("grep_search", '{"query": "foo"}', ToolOutcome.OK, chars=100),
            ToolCallRecord(
                "grep_search",
                '{"query": "foo"}',
                ToolOutcome.ERROR,
                chars=40,
                error_class=ToolErrorClass.TIMEOUT,
            ),
        ],
    )
    trace2 = RunTrace(row="review", first_request_input_tokens=4000)
    plan_comment = (
        "<!-- devops-roadmap-stage -->\n"
        "- **blocker** (defect in `src/foo.py`): missing check\n"
        "- **major** (missing test): no failure case\n"
    )
    facts = build_run_facts(
        traces=[trace1, trace2],
        phases=[
            PhaseFact(name="plan", seconds=42.5, size=8100),
            PhaseFact(name="review", seconds=12.0, size=1500),
        ],
        plan_state_text=plan_comment,
    )
    assert facts.tool_calls == {"grep_search": 2, "read_file": 2}
    assert facts.repeat_reads == 1
    assert facts.repeat_searches == 1
    assert facts.tool_errors == 1
    assert facts.context_tokens == 12000
    assert facts.open_findings == 2
    assert [(p.name, p.seconds, p.size) for p in facts.phases] == [
        ("plan", 42.5, 8100),
        ("review", 12.0, 1500),
    ]


def test_normalize_answer_probabilities_sum_to_one() -> None:
    ans = normalize_answer(
        "cause",
        {"unclear_issue": 0.7, "missing_context": 0.3},
    )
    assert ans.selected == "unclear_issue"
    assert ans.probability == pytest.approx(0.7)
    assert sum(ans.options.values()) == pytest.approx(1.0)
    empty = normalize_answer("cause", {})
    assert (empty.selected, empty.probability) == ("other", pytest.approx(1.0))
    zeros = normalize_answer("cause", {"a": 0.0, "b": 0.0})
    assert sum(zeros.options.values()) == pytest.approx(1.0)
    ctx_facts = build_run_facts(
        attempt_context=AttemptContext(start_time=0.0, input_token_samples=[350], tool_errors=2)
    )
    assert (ctx_facts.context_tokens, ctx_facts.tool_errors) == (350, 2)


def test_sample_mode_is_deterministic_and_matches_target_rate() -> None:
    first = [
        should_evaluate(
            EvaluateMode.SAMPLE,
            sample_share=0.1,
            job="stage",
            repo=REPO,
            item=i,
            attempt=1,
            success=True,
        )
        for i in range(1, 10001)
    ]
    second = [
        should_evaluate(
            EvaluateMode.SAMPLE,
            sample_share=0.1,
            job="stage",
            repo=REPO,
            item=i,
            attempt=1,
            success=True,
        )
        for i in range(1, 10001)
    ]
    assert first == second
    assert 900 <= sum(first) <= 1100


def test_evaluation_line_sanitizes_spaces_and_long_names() -> None:
    facts = build_run_facts(context_tokens=500)
    ans = normalize_answer("q" * 80, {"bad cause with spaces": 1.0})
    line = format_evaluation_line(
        job="stage",
        repo=REPO,
        item=12,
        attempt=2,
        outcome="ok",
        facts=facts,
        answers=[ans],
    )
    assert line.startswith(EVALUATION_LINE_PREFIX + " ")
    assert "job=stage" in line
    assert f"repo={REPO}" in line
    assert "item=#12" in line
    assert "attempt=2" in line
    assert "cause=other" not in line  # wait: only question "cause" populates cause=
    assert "other=other" in line
    assert "q" * 80 not in line
    assert "bad cause" not in line

    cause_line = format_evaluation_line(
        job="stage",
        repo=REPO,
        item=12,
        attempt=2,
        outcome="ok",
        facts=facts,
        answers=[normalize_answer("cause", {"bad cause with spaces": 1.0})],
    )
    assert "cause=other" in cause_line


def _run_stage_with_eval(
    caplog: pytest.LogCaptureFixture,
    *,
    mode: EvaluateMode,
    staged: bool,
    model_fn: Callable[..., dict[str, dict[str, float]]] | None = None,
) -> tuple[StageJobExit, list[str], list[str], str]:
    store = InMemoryRoadmapStore(repo=REPO)
    num = store.seed_issue(
        "fix(ci): eval test",
        fields={
            ItemField.STATUS: "Ready",
            ItemField.PRIORITY: "P1-High",
            ItemField.VALUE: "High",
            ItemField.EFFORT: "Low",
            ItemField.OWNER: "Service",
        },
    )
    item = store.item(num)
    assert item is not None
    store.set_marks(item, {StageRecordKey.JOB: "stage-job-1"})
    plan = StagePlan(
        repo=REPO,
        attempts=[StageAttempt(num, plan_calls=1, tokens=200, seconds=5)],
        failed=[]
        if staged
        else [
            StageFailure(
                number=num,
                title="fix(ci): eval test",
                error="plan failed",
                failure_class=FailureClass.PLAN_DEFECT,
                step=StepName.PLAN,
            )
        ],
    )
    applied = StageApplied(staged=(num,) if staged else ())

    caplog.clear()
    with caplog.at_level(logging.INFO):
        res = finish_stage_job(
            store,
            repo=REPO,
            item=num,
            job="stage-job-1",
            windows=None,
            plan=plan,
            applied=applied,
            now=NOW,
            known=True,
        )
        _ = evaluate_attempt(
            job=RoadmapJob.STAGE,
            repo=REPO,
            item=num,
            attempt=1,
            success=staged,
            mode=mode,
            sample_share=0.1,
            facts=build_run_facts(context_tokens=100),
            ask_model=model_fn,
        )
    result_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith(LINE_PREFIX)
    ]
    eval_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith(EVALUATION_LINE_PREFIX)
    ]
    return res.exit_code, result_lines, eval_lines, store.item(num).body  # type: ignore[union-attr]


def test_stage_evaluation_off_failures_all_and_model_error(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    exit_off, res_off, eval_off, _ = _run_stage_with_eval(
        caplog, mode=EvaluateMode.OFF, staged=False
    )
    assert eval_off == []

    def _ok_model(_job: RoadmapJob, _facts: Any, _questions: Any) -> dict[str, dict[str, float]]:
        return {
            "cause": {"unclear_issue": 0.7, "missing_context": 0.3},
            "repeated_common_info": {"yes": 0.2, "no": 0.8},
            "open_findings_scope": {
                "plan_defect": 0.9,
                "outside_issue": 0.1,
                "none": 0.0,
            },
        }

    exit_fail, res_fail, eval_fail, _ = _run_stage_with_eval(
        caplog, mode=EvaluateMode.FAILURES, staged=False, model_fn=_ok_model
    )
    assert res_fail == res_off
    assert exit_fail == exit_off
    assert len(eval_fail) == 1
    assert "job=stage" in eval_fail[0]
    assert f"repo={REPO}" in eval_fail[0]
    assert "attempt=1" in eval_fail[0]
    assert "cause=unclear_issue" in eval_fail[0]
    assert "open_findings_scope=plan_defect" in eval_fail[0]

    def _boom(_job: RoadmapJob, _facts: Any, _questions: Any) -> dict[str, dict[str, float]]:
        raise RuntimeError("decision model offline")

    exit_err, res_err, eval_err, _ = _run_stage_with_eval(
        caplog, mode=EvaluateMode.FAILURES, staged=False, model_fn=_boom
    )
    assert res_err == res_off
    assert exit_err == exit_off
    assert len(eval_err) == 1
    assert "outcome=unavailable" in eval_err[0]

    exit_succ_off, res_succ_off, eval_succ_off, _ = _run_stage_with_eval(
        caplog, mode=EvaluateMode.OFF, staged=True
    )
    exit_succ_all, res_succ_all, eval_succ_all, _ = _run_stage_with_eval(
        caplog, mode=EvaluateMode.ALL, staged=True, model_fn=_ok_model
    )
    assert res_succ_all == res_succ_off
    assert exit_succ_all == exit_succ_off
    assert eval_succ_off == []
    assert len(eval_succ_all) == 1


def test_ask_decision_model_and_stage_hook_wiring(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
) -> None:
    fake_result = SimpleNamespace(
        response=SimpleNamespace(
            provider_details={
                "probabilities": {
                    "cause": {"unclear_issue": 0.8, "missing_context": 0.2},
                }
            }
        ),
        output=SimpleNamespace(
            cause="unclear_issue",
            repeated_common_info="no",
            open_findings_scope="none",
        ),
    )

    class _FakeAgent:
        def run_sync(self, _prompt: str) -> SimpleNamespace:
            return fake_result

    monkeypatch.setattr(eval_mod, "create_jev_model", lambda **_kw: object())
    monkeypatch.setattr(eval_mod, "build_agent", lambda *_a, **_kw: _FakeAgent())

    facts = build_run_facts(context_tokens=200)
    probs = ask_decision_model(RoadmapJob.STAGE, facts, questions_for_job(RoadmapJob.STAGE))
    assert probs["cause"] == {"unclear_issue": 0.8, "missing_context": 0.2}
    assert probs["repeated_common_info"] == {"no": 1.0}

    config(roadmap={"stage": {"evaluate": "failures"}})
    plan = StagePlan(
        repo=REPO,
        attempts=[
            StageAttempt(42, plan_calls=1, tokens=200, seconds=5, phase_seconds={"plan": 5.0})
        ],
        failed=[
            StageFailure(
                number=42,
                title="fix(ci): eval",
                error="plan failed",
                failure_class=FailureClass.PLAN_DEFECT,
                step=StepName.PLAN,
            )
        ],
    )
    caplog.clear()
    with caplog.at_level(logging.INFO):
        log_stage_attempts(plan, StageApplied(), repo=REPO)
    eval_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith(EVALUATION_LINE_PREFIX)
    ]
    assert len(eval_lines) == 1
    assert "item=#42" in eval_lines[0]
    assert "cause=unclear_issue" in eval_lines[0]


def test_eval_grades_prints_cause_shares_only_with_five_or_more(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    loki = LokiFake()
    with caplog.at_level(logging.INFO):
        for i in range(5):
            cause = "unclear_issue" if i < 3 else "missing_context"
            logging.getLogger("devops_cli.roadmap.job_result").info(
                "%s job=stage repo=%s item=#%d result=failed success=false "
                "class=plan_defect infra=false first_pass=false version=0.293.0",
                LINE_PREFIX,
                REPO,
                i + 1,
            )
            logging.getLogger("devops_cli.roadmap.attempt_evaluation").info(
                "%s job=stage repo=%s item=#%d attempt=1 outcome=ok "
                "repeat_reads=0 repeat_searches=0 tool_errors=0 context_tokens=100 "
                "open_findings=0 cause=%s cause_prob=0.80",
                EVALUATION_LINE_PREFIX,
                REPO,
                i + 1,
                cause,
            )
        for i in range(4):
            logging.getLogger("devops_cli.roadmap.job_result").info(
                "%s job=implement repo=%s item=#%d result=stopped success=false "
                "class=tests_lost infra=false first_pass=false version=0.293.0",
                LINE_PREFIX,
                REPO,
                i + 10,
            )
            logging.getLogger("devops_cli.roadmap.attempt_evaluation").info(
                "%s job=implement repo=%s item=#%d attempt=1 outcome=ok "
                "repeat_reads=0 repeat_searches=0 tool_errors=0 context_tokens=100 "
                "open_findings=0 cause=%s cause_prob=0.90",
                EVALUATION_LINE_PREFIX,
                REPO,
                i + 10,
                "tool_error",
            )
    for rec in caplog.records:
        msg = rec.getMessage()
        if msg.startswith((LINE_PREFIX, EVALUATION_LINE_PREFIX)):
            if "job=stage" in msg:
                loki.push(STAGE_STREAM, msg)
            else:
                loki.push(SERVICE_STREAM, JsonLogFormatter().format(rec))
    loki.serve(web)

    report = grade_report(GradeWindow.D7, None, LOKI_URL, now=NOW)
    rendered = render_grade_report(report)
    assert "unclear_issue" in rendered
    assert "0.6" in rendered
    assert "missing_context" in rendered
    assert "0.4" in rendered
    # implement has only 4 evaluated attempts (< 5), so no cause share for implement
    assert "implement: tool_error" not in rendered
    assert "tool_error 1.0" not in rendered


def _stub_decision_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub `ask_decision_model` dependencies with a deterministic response."""
    fake_result = SimpleNamespace(
        response=SimpleNamespace(
            provider_details={"probabilities": {"cause": {"tool_error": 0.9, "other": 0.1}}}
        ),
        output=SimpleNamespace(
            cause="tool_error",
            repeated_common_info="yes",
            open_findings_scope="none",
        ),
    )

    class _FakeAgent:
        def run_sync(self, _prompt: str) -> SimpleNamespace:
            return fake_result

    monkeypatch.setattr(eval_mod, "create_jev_model", lambda **_kw: object())
    monkeypatch.setattr(eval_mod, "build_agent", lambda *_a, **_kw: _FakeAgent())


def _write_outcome(folders: RunFolders, outcome: StageOutcome) -> None:
    folders.out.mkdir(mode=0o700, exist_ok=True)
    (folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE).write_text(
        outcome.model_dump_json(), encoding="utf-8"
    )


@pytest.mark.usefixtures("keyring_store", "stage_pre_commit")
def test_stage_agent_phase_records_trace_facts_in_outcome(
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Coder agent phase builds `outcome.facts` from captured messages: repeated reads,
    repeated `grep` searches, tool errors, per-tool counts, and first-request input tokens (#8987)."""
    import pydantic_ai_harness.file_system._toolset as fs_toolset

    _ = github_api

    async def _no_rg_subprocess(_scope: Any) -> bool:
        return False

    monkeypatch.setattr(fs_toolset, "_searches_in_workspace", _no_rg_subprocess)
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    folders = RunFolders(tmp_path / "run").make()
    number = seed_stageable(store)
    current = datetime.now(UTC)
    assert (
        prepare_stage_job(
            store,
            folders,
            repo=STAGE_REPO,
            item=number,
            source=stage_repo.clone,
            now=current,
        )
        is None
    )

    def _write_plan() -> None:
        target = (
            folders.work
            / "model-clone"
            / "openspec"
            / "changes"
            / "1-the-job-drops-a-comment"
            / "design.md"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# Design\n", encoding="utf-8")

    script = ModelScript(
        tool_call("read_file", path="README.md"),
        tool_call("read_file", path="README.md"),
        tool_call("grep", pattern="schema", path="openspec"),
        tool_call("grep", pattern="schema", path="openspec"),
        tool_call("read_file", path="README.md", offset=0),
        say("done"),
        cached=100,
        effects={6: _write_plan},
    )
    with pytest.MonkeyPatch.context() as patch:
        fail_the_github_lookup(patch)
        outcome = run_stage_agent(folders, model=script.model())

    assert outcome is not None
    raw = json.loads((folders.out / CONST_ROADMAP_PHASE_OUTCOME_FILE).read_text(encoding="utf-8"))
    facts = raw.get("facts")
    assert facts is not None
    assert facts["repeat_reads"] == 1
    assert facts["repeat_searches"] == 1
    assert facts["tool_errors"] == 1
    assert facts["tool_calls"] == {"grep": 2, "read_file": 3}
    assert facts["context_tokens"] > 0
    assert facts["context_tokens"] < outcome.input_tokens
    assert outcome.facts is not None
    assert outcome.facts.context_tokens == facts["context_tokens"]


@pytest.mark.parametrize("end", [StageEnd.PROVIDER, StageEnd.CI_INFRA, StageEnd.TIMEOUT])
@pytest.mark.usefixtures("keyring_store", "stage_pre_commit")
def test_publish_phase_evaluates_provider_ci_infra_and_timeout_with_trace_facts(
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
    end: StageEnd,
) -> None:
    """`publish` forwards `outcome.facts` to evaluation on `provider`, `ci_infra`, and `timeout`
    ends, with `open_findings=unknown` (#8987)."""
    _ = github_api
    _stub_decision_model(monkeypatch)
    config(roadmap={"stage": {"evaluate": "failures", "job": "stage-job-1"}})
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    current = datetime.now(UTC)
    run_at = current - timedelta(hours=4) if end is StageEnd.TIMEOUT else current
    folders, number = prepare_run(store, stage_repo, tmp_path, now=run_at)
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.JOB: "stage-job-1",
            StageRecordKey.JOB_AT: run_at.isoformat(),
            StageRecordKey.JOB_DEADLINE: (run_at + timedelta(hours=3)).isoformat(),
        },
    )
    hand_over(folders, plan_files(current.date()))
    trace_facts = eval_mod.RunFacts(
        tool_calls={"grep": 2, "read_file": 3},
        repeat_reads=1,
        repeat_searches=1,
        tool_errors=1,
        context_tokens=150,
    )
    outcome = StageOutcome(
        end=end,
        requests=5,
        tool_calls=5,
        input_tokens=900,
        output_tokens=120,
        seconds=12,
        facts=trace_facts,
    )
    _write_outcome(folders, outcome)

    caplog.clear()
    with caplog.at_level(logging.INFO):
        publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=current)

    eval_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith(EVALUATION_LINE_PREFIX)
    ]
    assert len(eval_lines) == 1
    assert "repeat_reads=1" in eval_lines[0]
    assert "repeat_searches=1" in eval_lines[0]
    assert "tool_errors=1" in eval_lines[0]
    assert "context_tokens=150" in eval_lines[0]
    assert "open_findings=unknown" in eval_lines[0]


@pytest.mark.usefixtures("keyring_store", "stage_pre_commit")
def test_kilo_outcome_and_stage_error_end_emit_unknown_trace_facts(
    stage_repo: StageRepo,
    github_api: GitHubApiFake,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    config: Callable[..., Any],
) -> None:
    """A Kilo outcome (no `facts`) and a pre-agent `stage_error_end` log `unknown` for missing
    trace counts instead of fabricated zeros (#8987)."""
    _ = github_api
    _stub_decision_model(monkeypatch)
    config(roadmap={"stage": {"evaluate": "failures", "job": "stage-job-1"}})
    get_github_rate_limiter().update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    current = datetime.now(UTC)
    folders, number = prepare_run(store, stage_repo, tmp_path, now=current)
    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            StageRecordKey.JOB: "stage-job-1",
            StageRecordKey.JOB_AT: current.isoformat(),
            StageRecordKey.JOB_DEADLINE: (current + timedelta(hours=3)).isoformat(),
        },
    )
    hand_over(folders, plan_files(current.date()))
    _write_outcome(
        folders,
        StageOutcome(end=StageEnd.PROVIDER, input_tokens=700, output_tokens=80, seconds=9),
    )

    caplog.clear()
    with caplog.at_level(logging.INFO):
        publish_stage_job(store, folders, repo=STAGE_REPO, item=number, now=current)
    kilo_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith(EVALUATION_LINE_PREFIX)
    ]
    assert len(kilo_lines) == 1
    for token in (
        "repeat_reads=unknown",
        "repeat_searches=unknown",
        "tool_errors=unknown",
        "context_tokens=unknown",
        "open_findings=unknown",
    ):
        assert token in kilo_lines[0]

    caplog.clear()
    with caplog.at_level(logging.INFO):
        stage_error_end(
            GitOperationError("git failed"),
            store,
            STAGE_REPO,
            number,
            None,
            None,
            known=False,
        )
    err_lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith(EVALUATION_LINE_PREFIX)
    ]
    assert len(err_lines) == 1
    for token in (
        "repeat_reads=unknown",
        "repeat_searches=unknown",
        "tool_errors=unknown",
    ):
        assert token in err_lines[0]


def test_calibration_cli_reports_retained_and_removed_offline() -> None:
    from pathlib import Path

    from typer.testing import CliRunner

    from devops_cli.main import app
    from devops_cli.roadmap.attempt_calibration import (
        REASON_NO_FITTED_CUT,
        REASON_NO_GAIN_FAILURE_CLASS,
        REASON_NO_GAIN_RUN_FACTS,
    )

    fixture_dir = Path("tests/fixtures/roadmap_eval/calibration")
    result = CliRunner().invoke(
        app,
        ["roadmap", "eval", "calibrate", "--cases", str(fixture_dir)],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert set(payload) == {"attempts", "retained", "removed"}
    assert payload["attempts"] == 12
    assert len(payload["retained"]) == 1
    retained = payload["retained"][0]
    assert set(retained) == {"name", "agreement", "cut"}
    assert retained["name"] == "cause"
    assert 0.0 <= retained["agreement"] <= 1.0
    assert retained["agreement"] >= 0.80
    assert retained["cut"] == pytest.approx(0.9)

    removed_by_name = {entry["name"]: entry["reason"] for entry in payload["removed"]}
    assert removed_by_name == {
        "open_findings_scope": REASON_NO_FITTED_CUT,
        "failure_class_echo": REASON_NO_GAIN_FAILURE_CLASS,
        "repeated_common_info": REASON_NO_GAIN_RUN_FACTS,
    }


def test_calibration_baseline_tie_names_failure_class_and_unseen_falls_back() -> None:
    from devops_cli.roadmap.attempt_calibration import (
        REASON_NO_GAIN_FAILURE_CLASS,
        CalibrationBar,
        CalibrationCase,
        CalibrationRunFacts,
        QuestionRecord,
        calibrate_cases,
    )

    # Every case has the same failure class and run-facts pattern, so both baselines tie at 1.0.
    # Also add one unique failure_class + unique run_facts pattern so held-out halves hit fallback.
    cases: list[tuple[str, CalibrationCase]] = []
    for idx in range(1, 9):
        fc = "rare_only_once" if idx == 8 else "plan_defect"
        rr = 5 if idx == 8 else 0
        cases.append(
            (
                f"c{idx:02d}",
                CalibrationCase(
                    job="stage",
                    repo="example/repo",
                    item=idx,
                    attempt=1,
                    failure_class=fc,
                    run_facts=CalibrationRunFacts(repeat_reads=rr, tool_errors=0),
                    questions={
                        "tied_question": QuestionRecord(
                            answer="same_label", probability=0.95, label="same_label"
                        )
                    },
                ),
            )
        )
    report = calibrate_cases(cases, CalibrationBar(min_agreement=0.80, min_coverage=0.50, seed=0))
    assert report.attempts == 8
    assert report.retained == []
    assert [(r.name, r.reason) for r in report.removed] == [
        ("tied_question", REASON_NO_GAIN_FAILURE_CLASS)
    ]


def test_calibration_folder_validation_errors(tmp_path: Path) -> None:
    from devops_cli.roadmap.attempt_calibration import BAR_FILENAME, load_calibration_folder

    missing_dir = tmp_path / "does-not-exist"
    with pytest.raises(ConfigurationError, match="does not exist"):
        load_calibration_folder(missing_dir)

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ConfigurationError, match=BAR_FILENAME):
        load_calibration_folder(empty_dir)

    (empty_dir / BAR_FILENAME).write_text("{bad json", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Could not read calibration JSON"):
        load_calibration_folder(empty_dir)

    (empty_dir / BAR_FILENAME).write_text(json.dumps({"min_agreement": 2.0}), encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Invalid calibration bar"):
        load_calibration_folder(empty_dir)

    (empty_dir / BAR_FILENAME).write_text(json.dumps({"min_agreement": 0.8}), encoding="utf-8")
    with pytest.raises(ConfigurationError, match="No calibration case JSON"):
        load_calibration_folder(empty_dir)

    (empty_dir / "bad_case.json").write_text(json.dumps({"job": "stage"}), encoding="utf-8")
    with pytest.raises(ConfigurationError, match="Invalid calibration case"):
        load_calibration_folder(empty_dir)
