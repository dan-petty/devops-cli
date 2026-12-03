"""The live run of the golden set and its score: the real stage planner on a case, with a faked
model (#3028)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart

from devops_cli.ai.client.models import (
    AIClientError,
    AICredentialsError,
    StructuredOutputValidationError,
)
from devops_cli.config.defaults import DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS
from devops_cli.exceptions import GitOperationError
from devops_cli.roadmap.clone_git import checkout_at
from devops_cli.roadmap.stage import stage_eval_render, stage_eval_run
from devops_cli.roadmap.stage.stage import StagedChange, plan_item
from devops_cli.roadmap.stage.stage_change import StageProposal
from devops_cli.roadmap.stage.stage_eval_cases import (
    CASES_DIRECTORY,
    DefectType,
    GateName,
    StageCase,
    load_cases,
)
from devops_cli.roadmap.stage.stage_eval_gates import PENDING_GATES, replay_all
from devops_cli.roadmap.stage.stage_eval_render import render_score, score_json
from devops_cli.roadmap.stage.stage_eval_run import (
    CaseRun,
    Outcome,
    RecordingClient,
    item_of,
    run_case,
    run_cases,
)
from devops_cli.roadmap.stage.stage_eval_score import score_runs
from tests.support.builders import make_stage_proposal
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_stage import VALID_REPORT, StageRepo, validate_args
from tests.support.scripted_model import Script, call

if TYPE_CHECKING:
    from devops_cli.roadmap.stage.stage import StageClient
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = pytest.mark.usefixtures("keyring_store")

CHANGE = "1-the-job-drops-a-comment"


@pytest.fixture(scope="module")
def cases() -> list[StageCase]:
    return load_cases(REPO_ROOT / CASES_DIRECTORY)


@pytest.fixture
def openspec(openspec_fake: OpenSpecFake) -> OpenSpecFake:
    openspec_fake.script_sequence(validate_args(CHANGE), (0, VALID_REPORT))
    return openspec_fake


def _live_case(cases: list[StageCase], repo: StageRepo) -> StageCase:
    """A case about issue #1 of the sample repository, staged on its head commit, with one known
    `missing_path` defect."""
    base = next(case for case in cases if case.defect_types() >= {DefectType.MISSING_PATH})
    defect = next(d for d in base.defects if d.type is DefectType.MISSING_PATH)
    return base.model_copy(
        update={
            "issue": 1,
            "title": "fix(roadmap): the job drops a comment",
            "issue_body": "The job drops the last comment of a thread.",
            "change": CHANGE,
            "base_commit": repo.git("rev-parse", "HEAD"),
            "defects": (defect,),
        }
    )


def _naming(path: str) -> StageProposal:
    """The sample proposal, with a second changed file `path` that no group creates."""
    group = make_stage_proposal().groups[0]
    return make_stage_proposal(
        groups=[group.model_copy(update={"changes": [*group.changes, path]})]
    )


def _client(_model_fake: ModelFake) -> StageClient:
    from devops_cli.ai.client import get_llm_client

    return get_llm_client(task="analysis")


def test_a_reply_with_a_missing_path_is_caught_and_the_second_reply_is_staged(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    stage_repo.track({"tests/security/test_sample.py": ""})
    model_fake.answer(_naming("tests/test_missing.py"), make_stage_proposal())

    run = run_case(case, _client(model_fake), stage_repo.clone)

    assert (run.outcome, run.calls) == (Outcome.STAGED, 2)
    assert run.first is not None
    assert run.first[GateName.KIND] == []
    assert "`tests/test_missing.py`" in run.first[GateName.PATHS][0]


def test_a_case_with_a_toolbox_model_plans_with_the_tools_and_the_first_plan_is_judged(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    """The model reads a file, gives a plan with a missing path, and gives a good plan after the
    return. The recorder counts the two plan runs and keeps the first plan, which the gates judge."""
    case = _live_case(cases, stage_repo)
    stage_repo.track({"tests/security/test_sample.py": ""})
    script = Script(
        call("read_file", path="src/devops_cli/sample.py"),
        _naming("tests/test_missing.py"),
        make_stage_proposal(),
    )

    run = run_case(case, _client(model_fake), stage_repo.clone, toolbox=script.model())

    read_back = [
        str(part.content)
        for message in script.seen[1]
        for part in getattr(message, "parts", ())
        if isinstance(part, ToolReturnPart)
    ]
    assert (run.outcome, run.calls, read_back[0].splitlines()[0]) == (
        Outcome.STAGED,
        2,
        "1: def keep(comments):",
    )
    assert run.first is not None
    assert "`tests/test_missing.py`" in run.first[GateName.PATHS][0]
    assert model_fake.call_count == 0


def test_a_plan_run_that_spends_its_budget_ends_the_case_refused_with_the_limit(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    read = ToolCallPart("read_file", {"path": "src/devops_cli/sample.py"})
    script = Script(ModelResponse(parts=[read] * (DEFAULT_ROADMAP_STAGE_MAX_TOOL_CALLS + 1)))

    run = run_case(case, _client(model_fake), stage_repo.clone, toolbox=script.model())

    assert (run.outcome, run.first, "tool_calls_limit" in run.reason) == (
        Outcome.REFUSED,
        None,
        True,
    )


def test_a_first_reply_that_passes_has_no_problem(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(make_stage_proposal())

    run = run_case(case, _client(model_fake), stage_repo.clone)

    assert (run.outcome, run.calls, run.first) == (
        Outcome.STAGED,
        1,
        {
            GateName.PATHS: [],
            GateName.KIND: [],
            GateName.CRITERIA: [],
            GateName.CONTENT: [],
            GateName.PROMPT_KEYS: [],
        },
    )


def test_a_plan_that_the_checks_refuse_after_each_return_ends_refused(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(_naming("tests/test_missing.py"))

    run = run_case(case, _client(model_fake), stage_repo.clone)

    assert (run.outcome, run.calls) == (Outcome.REFUSED, 1 + 3)
    assert "`tests/test_missing.py`" in run.reason


def test_a_failed_model_call_ends_the_case_failed_with_no_first_reply(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(AIClientError("the model is down"))

    run = run_case(case, _client(model_fake), stage_repo.clone)

    assert (run.outcome, run.reason, run.first) == (
        Outcome.FAILED,
        "provider: the model is down",
        None,
    )


@pytest.mark.parametrize(
    ("error", "expected_class", "forbidden"),
    [
        (
            AIClientError("rate limited", status=429),
            "gateway_429",
            ("schema_refusal", "provider", "timeout"),
        ),
        (
            AIClientError("provider failed", status=500),
            "provider",
            ("schema_refusal", "gateway_429", "timeout"),
        ),
        (
            AIClientError("timed out", timed_out=True),
            "timeout",
            ("schema_refusal", "gateway_429", "provider"),
        ),
        (
            StructuredOutputValidationError(
                "invalid schema", violations=1, error_types=("missing",)
            ),
            "schema_refusal",
            ("gateway_429", "provider", "timeout"),
        ),
    ],
    ids=["gateway-429", "provider-500", "timeout", "schema-refusal"],
)
def test_a_failed_case_separates_infrastructure_errors_from_schema_refusal_and_masks(
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
    error: AIClientError,
    expected_class: str,
    forbidden: tuple[str, ...],
) -> None:
    """Failed runs classify 429, timeout, provider errors, and schema refusals and mask secrets (#6324)."""
    monkeypatch.setattr(stage_eval_run, "mask_secrets", lambda text: f"[MASKED:{len(text)}]")
    case = _live_case(cases, stage_repo)
    model_fake.answer(error)

    run = run_case(case, _client(model_fake), stage_repo.clone)

    assert run.outcome is Outcome.FAILED
    assert run.reason.startswith(f"{expected_class}: ")
    assert "[MASKED:" in run.reason
    assert str(error) not in run.reason
    assert not any(name in run.reason for name in forbidden)


def test_render_score_and_score_json_include_case_runs_and_mask_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both text and JSON reports list each case with its outcome and masked reason (#6324)."""
    monkeypatch.setattr(stage_eval_render, "mask_secrets", lambda _text: "[MASKED]")
    run = CaseRun("101-sample-case", Outcome.FAILED, "token=raw-secret-value", 0, None)
    score = score_runs("model-x", [], [run])

    text = render_score(score, gateway="http://gateway.example.com")
    payload = json.loads(score_json(score, gateway="http://gateway.example.com", taken="now"))

    assert any(
        "101-sample-case" in line and "failed" in line and "[MASKED]" in line
        for line in text.splitlines()
    )
    assert "raw-secret-value" not in text
    assert payload["case_runs"] == [
        {
            "name": "101-sample-case",
            "arm": "A",
            "outcome": "failed",
            "reason": "[MASKED]",
            "first": None,
            "plan_check": None,
        }
    ]
    assert "raw-secret-value" not in json.dumps(payload)


def test_a_model_that_breaks_the_schema_twice_has_no_first_reply_and_scores_as_neither(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(StructuredOutputValidationError("no answer fits the schema", violations=2))

    run = run_case(case, _client(model_fake), stage_repo.clone)
    score = score_runs("m", [case], [run])

    assert (run.outcome, run.first) == (Outcome.FAILED, None)
    row = next(r for r in score.rows if r.type is DefectType.MISSING_PATH)
    assert (row.cases, row.avoided, row.caught, row.rate) == (1, 0, 0, 0.0)


def test_a_commit_that_git_cannot_check_out_ends_its_case_failed_and_the_next_case_runs(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    lacking = case.model_copy(update={"name": "a-lacking", "base_commit": "1" * 40})
    model_fake.answer(make_stage_proposal())

    runs = run_cases([lacking, case], _client(model_fake), stage_repo.clone)

    assert [(run.name, run.outcome, run.first is None) for run in runs] == [
        ("a-lacking", Outcome.FAILED, True),
        (case.name, Outcome.STAGED, False),
    ]
    assert "worktree" in runs[0].reason
    assert model_fake.call_count == 1


def test_rejected_credentials_stop_the_run(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(AICredentialsError("rejected"))

    with pytest.raises(AICredentialsError) as raised:
        run_cases([case, case], _client(model_fake), stage_repo.clone)
    assert raised.value.error_code == "LLM_INFERENCE_ERROR"
    assert model_fake.call_count == 1


def test_the_model_reads_the_issue_text_of_the_case(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(make_stage_proposal())

    run_case(case, _client(model_fake), stage_repo.clone)

    request: dict[str, Any] = json.loads(model_fake.calls[0].prompt)
    assert (request["number"], request["body"]) == (1, case.issue_body)
    assert item_of(case).title == case.title


def test_plan_item_plans_one_item_in_a_checkout_and_the_recorder_keeps_the_replies(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    model_fake.answer(make_stage_proposal())
    recorder = RecordingClient(_client(model_fake))

    planned = plan_item(
        item_of(case),
        client=recorder,
        checkout=stage_repo.clone,
        sha=case.base_commit,
    )

    assert isinstance(planned, StagedChange)
    assert (planned.target.change, recorder.calls, len(recorder.replies)) == (CHANGE, 1, 1)


def test_a_commit_that_the_repository_lacks_fails_and_leaves_no_worktree_and_no_folder(
    stage_repo: StageRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))

    with (
        pytest.raises(GitOperationError, match="worktree"),
        checkout_at(stage_repo.clone, "0" * 40, operation="test"),
    ):
        pass

    assert list(scratch.iterdir()) == []
    assert stage_repo.git("worktree", "list").count("\n") == 0


def test_a_checkout_is_the_tracked_files_of_the_commit_and_is_removed(
    stage_repo: StageRepo,
) -> None:
    sha = stage_repo.git("rev-parse", "HEAD")
    stage_repo.track({"later.txt": "later"})

    with checkout_at(stage_repo.clone, sha, operation="test") as tree:
        names = {path.name for path in tree.rglob("*") if path.is_file()}
        assert "sample.py" in names
        assert "later.txt" not in names
    assert not tree.exists()


# ── The score ─────────────────────────────────────────────────────────────────


def _run(name: str, first: dict[GateName, list[str]] | None) -> CaseRun:
    outcome = Outcome.STAGED if first is not None else Outcome.FAILED
    return CaseRun(name, outcome, "", 1, first)


def test_a_reply_of_placeholders_ends_the_case_degenerate_after_one_call_and_the_score_counts_it(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    group = (
        make_stage_proposal()
        .groups[0]
        .model_copy(update={"test": "x", "implementation": "placeholder", "documentation": None})
    )
    model_fake.answer(
        make_stage_proposal(why="x", existing_tool="x", feasibility=["x"], groups=[group])
    )

    run = run_case(case, _client(model_fake), stage_repo.clone)
    score = score_runs("model-x", [case], [run])

    assert (run.outcome, run.calls) == (Outcome.DEGENERATE, 1)
    assert (score.ended[Outcome.DEGENERATE], score.ended[Outcome.REFUSED]) == (1, 0)


def test_the_score_counts_avoided_and_caught_defects_for_each_type_that_a_gate_catches(
    cases: list[StageCase],
) -> None:
    paths = [c for c in cases if DefectType.MISSING_PATH in c.defect_types()][:4]
    clean: dict[GateName, list[str]] = {GateName.PATHS: [], GateName.KIND: []}
    refused = {GateName.PATHS: ["a path is missing"], GateName.KIND: []}
    runs = [
        _run(paths[0].name, clean),
        _run(paths[1].name, clean),
        _run(paths[2].name, refused),
        _run(paths[3].name, None),
    ]

    score = score_runs("model-x", paths, runs)

    row = next(r for r in score.rows if r.type is DefectType.MISSING_PATH)
    assert (row.gate, row.cases, row.avoided, row.caught, row.rate) == (
        GateName.PATHS,
        4,
        2,
        1,
        0.5,
    )
    assert score.ended == {
        Outcome.STAGED: 3,
        Outcome.REFUSED: 0,
        Outcome.DEGENERATE: 0,
        Outcome.OVER_BUDGET: 0,
        Outcome.FAILED: 1,
    }


def test_a_type_with_no_gate_has_a_count_and_no_rate(
    cases: list[StageCase], monkeypatch: pytest.MonkeyPatch
) -> None:
    """No type waits for a gate now (#3208), so the test plans a gate for one type."""
    monkeypatch.setitem(PENDING_GATES, DefectType.IGNORES_EXISTING_CODE, "#9999")
    score = score_runs("model-x", cases, [])

    rows = {row.type: row for row in score.rows}

    pending = rows[DefectType.IGNORES_EXISTING_CODE]
    assert pending.gate is GateName.PENDING
    assert pending.cases > 0
    assert (pending.avoided, pending.rate) == (None, None)
    assert rows[DefectType.FALSE_PREMISE].gate is GateName.NONE
    assert rows[DefectType.FALSE_PREMISE].cases > 0
    assert rows[DefectType.OTHER].gate is GateName.CONTENT


def test_the_kind_row_has_a_count_and_no_rate_because_the_client_enforces_the_schema(
    cases: list[StageCase],
) -> None:
    kind = [c for c in cases if DefectType.CONTRIVED_TEST in c.defect_types()][:2]
    clean: dict[GateName, list[str]] = {GateName.PATHS: [], GateName.KIND: []}

    score = score_runs("m", kind, [_run(c.name, clean) for c in kind])

    row = next(r for r in score.rows if r.type is DefectType.CONTRIVED_TEST)
    assert (row.gate, row.cases, row.avoided, row.caught, row.rate) == (
        GateName.KIND,
        2,
        None,
        None,
        None,
    )


def test_the_total_is_the_share_of_avoided_defects_over_the_scored_types(
    cases: list[StageCase],
) -> None:
    paths = [c for c in cases if DefectType.MISSING_PATH in c.defect_types()][:2]
    clean: dict[GateName, list[str]] = {GateName.PATHS: [], GateName.CONTENT: []}
    refused = {GateName.PATHS: ["a path is missing"], GateName.CONTENT: []}

    score = score_runs("m", paths, [_run(paths[0].name, clean), _run(paths[1].name, refused)])

    # The two cases also hold `other` defects, which the content gate scores: both avoided.
    assert score.scored == (3, 4)
    assert score.total == 0.75
    assert score_runs("m", [], []).total is None


def test_the_golden_set_holds_the_placeholder_case_of_3174(cases: list[StageCase]) -> None:
    """The replay reports the case of #3174 and its one placeholder group (#3264)."""
    case = next(c for c in cases if c.pull == 3174)

    report = replay_all([case], registry=())

    assert [group["title"] for group in case.groups] == ["placeholder"]
    assert (case.defect_types(), case.defects[0].gate) == ({DefectType.OTHER}, GateName.NONE)
    assert [replay.case.name for replay in report.replays] == [case.name]
