"""The arms of the stage eval: the guide text of arm B in the planner input, the arm on each result
row, and the paired exact McNemar analysis of two arms (#5501)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.exceptions import ConfigurationError
from devops_cli.roadmap.stage.stage_change import render_change
from devops_cli.roadmap.stage.stage_eval_arms import (
    ArmRow,
    compare_arms,
    render_arms,
    rows_of_report,
)
from devops_cli.roadmap.stage.stage_eval_cases import (
    CASES_DIRECTORY,
    DefectType,
    GateName,
    StageCase,
    load_cases,
)
from devops_cli.roadmap.stage.stage_eval_guide import GUIDE_PATH, load_guide
from devops_cli.roadmap.stage.stage_eval_render import score_json
from devops_cli.roadmap.stage.stage_eval_run import CaseRun, Outcome, run_case
from devops_cli.roadmap.stage.stage_eval_score import score_runs
from tests.support.builders import make_stage_proposal
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_stage import VALID_REPORT, StageRepo, validate_args

if TYPE_CHECKING:
    from devops_cli.roadmap.stage.stage import StageClient
    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = pytest.mark.usefixtures("keyring_store")

CHANGE = "1-the-job-drops-a-comment"
Cli = Callable[..., Any]
# The sections of the guide that arm B adds to the planner input.
GUIDE_FILES = ("proposal.md", "tasks.md", "design.md", "spec delta")


@pytest.fixture(scope="module")
def cases() -> list[StageCase]:
    return load_cases(REPO_ROOT / CASES_DIRECTORY)


@pytest.fixture
def openspec(openspec_fake: OpenSpecFake) -> OpenSpecFake:
    openspec_fake.script_sequence(validate_args(CHANGE), (0, VALID_REPORT))
    return openspec_fake


def _live_case(cases: list[StageCase], repo: StageRepo) -> StageCase:
    """A case about issue #1 of the sample repository, staged on its head commit."""
    base = next(case for case in cases if case.defect_types() >= {DefectType.MISSING_PATH})
    return base.model_copy(
        update={
            "issue": 1,
            "title": "fix(roadmap): the job drops a comment",
            "issue_body": "The job drops the last comment of a thread.",
            "change": CHANGE,
            "base_commit": repo.git("rev-parse", "HEAD"),
            "defects": (),
        }
    )


def _client() -> StageClient:
    from devops_cli.ai.client import get_llm_client

    return get_llm_client(task="analysis")


def _seen(model_fake: ModelFake) -> str:
    """The system text and the request text of the first planner call."""
    call = model_fake.calls[0]
    return f"{call.system}\n{call.user}"


def test_no_arm_gives_the_planner_no_guide_text_and_names_arm_a(
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
    tmp_path: Path,
) -> None:
    guide = tmp_path / "guide.md"
    guide.write_text("GUIDE-MARKER-7f3a", encoding="utf-8")
    model_fake.answer(make_stage_proposal())

    run = run_case(_live_case(cases, stage_repo), _client(), stage_repo.clone)

    assert "GUIDE-MARKER-7f3a" not in _seen(model_fake)
    assert guide.read_text(encoding="utf-8") not in _seen(model_fake)
    assert run.arm == "A"


def test_arm_b_puts_the_guide_text_in_the_planner_input(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    guide = load_guide(REPO_ROOT / GUIDE_PATH)
    model_fake.answer(make_stage_proposal())

    run = run_case(_live_case(cases, stage_repo), _client(), stage_repo.clone, arm="B", guide=guide)

    assert guide in _seen(model_fake)
    assert run.arm == "B"
    assert run.first_plan_check == []
    for name in GUIDE_FILES:
        assert name in guide


def test_two_cases_read_the_guide_text_of_one_file_and_no_text_of_the_default_file(
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    openspec: OpenSpecFake,
    tmp_path: Path,
) -> None:
    other = tmp_path / "other-guide.md"
    other.write_text("A guide with new text, GUIDE-MARKER-9c1d.\n", encoding="utf-8")
    default = load_guide(REPO_ROOT / GUIDE_PATH)
    guide = load_guide(other)
    model_fake.answer(make_stage_proposal(), make_stage_proposal())
    first = _live_case(cases, stage_repo)
    second = first.model_copy(update={"name": "second-case"})

    for case in (first, second):
        run_case(case, _client(), stage_repo.clone, arm="B", guide=guide)

    for call in model_fake.calls:
        assert "GUIDE-MARKER-9c1d" in f"{call.system}\n{call.user}"
        assert default not in f"{call.system}\n{call.user}"


def test_a_missing_guide_file_raises_a_configuration_error_that_names_it(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"no-guide\.md"):
        load_guide(tmp_path / "no-guide.md")


def test_both_arms_leave_the_same_change_folder_for_the_same_reply(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    guide = load_guide(REPO_ROOT / GUIDE_PATH)
    model_fake.answer(make_stage_proposal(), make_stage_proposal())

    run_a = run_case(case, _client(), stage_repo.clone)
    run_b = run_case(case, _client(), stage_repo.clone, arm="B", guide=guide)

    assert run_a.plan is not None
    assert run_b.plan is not None
    created = date(2026, 12, 3)
    files_a = render_change(case.change, run_a.plan, frozenset(), created=created)
    files_b = render_change(case.change, run_b.plan, frozenset(), created=created)
    assert files_a == files_b
    assert run_a.first == run_b.first
    assert run_a.first_plan_check == run_b.first_plan_check


def test_the_stored_row_names_its_arm_and_a_row_with_no_arm_reads_as_arm_a() -> None:
    runs = [
        CaseRun("one", Outcome.STAGED, "", 1, {GateName.PATHS: []}, arm="A", first_plan_check=[]),
        CaseRun("two", Outcome.STAGED, "", 1, {GateName.PATHS: []}, arm="B", first_plan_check=[]),
    ]
    score = score_runs("model-x", [], runs)
    report = json.loads(score_json(score, gateway="http://gateway.example.com", taken="now"))
    old = {"name": "three", "outcome": "staged", "reason": ""}

    rows = rows_of_report({"case_runs": [*report["case_runs"], old]})

    assert [(row.name, row.arm) for row in rows] == [("one", "A"), ("two", "B"), ("three", "A")]


def _row(
    name: str,
    arm: str = "A",
    *,
    gates: dict[str, list[str]] | None = None,
    plan_check: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "arm": arm,
        "outcome": "staged",
        "reason": "",
        "first": {"paths": [], "criteria": []} if gates is None else gates,
        "plan_check": [] if plan_check is None else plan_check,
    }


def test_a_first_reply_with_a_gate_problem_is_a_fail() -> None:
    rows = rows_of_report(
        {"case_runs": [_row("a", gates={"paths": ["`x` is no path"], "kind": []})]}
    )

    assert [row.passed for row in rows] == [False]


def test_a_first_reply_with_a_plan_check_problem_and_no_gate_problem_is_a_fail() -> None:
    rows = rows_of_report({"case_runs": [_row("a", plan_check=["tasks.md: a rule"])]})

    assert [row.passed for row in rows] == [False]


def test_a_first_reply_with_no_problem_is_a_pass_and_a_case_with_no_reply_is_a_fail() -> None:
    no_reply = _row("b") | {"first": None, "plan_check": None}

    rows = rows_of_report({"case_runs": [_row("a"), no_reply]})

    assert [row.passed for row in rows] == [True, False]


def _pairs(both: int, b_only: int, a_only: int, neither: int) -> list[ArmRow]:
    rows: list[ArmRow] = []
    index = 0
    for count, a_pass, b_pass in (
        (both, True, True),
        (b_only, False, True),
        (a_only, True, False),
        (neither, False, False),
    ):
        for _ in range(count):
            index += 1
            rows += [ArmRow(f"case-{index}", "A", a_pass), ArmRow(f"case-{index}", "B", b_pass)]
    return rows


def test_fixed_discordant_pairs_give_the_exact_p_and_the_lift() -> None:
    result = compare_arms(_pairs(both=20, b_only=12, a_only=4, neither=15))

    assert result.pairs == 51
    assert (result.b_only, result.a_only) == (12, 4)
    assert round(result.p_value, 4) == 0.0768
    assert round(result.lift_points, 1) == 15.7


def test_no_discordant_pair_gives_p_1_and_a_case_in_one_arm_only_is_no_pair() -> None:
    rows = [*_pairs(both=3, b_only=0, a_only=0, neither=2), ArmRow("lonely", "B", True)]

    result = compare_arms(rows)

    assert (result.pairs, result.p_value, result.lift_points) == (5, 1.0, 0.0)


def test_repeats_of_a_case_count_by_their_majority() -> None:
    rows = [
        *(ArmRow("c", "A", passed) for passed in (True, True, False)),
        *(ArmRow("c", "B", passed) for passed in (False, False, True)),
    ]

    result = compare_arms(rows)

    assert (result.a_only, result.b_only) == (1, 0)


def test_render_arms_states_the_counts_the_p_and_the_lift() -> None:
    text = render_arms(compare_arms(_pairs(both=20, b_only=12, a_only=4, neither=15)))

    assert "51" in text
    assert "0.0768" in text
    assert "15.7" in text


def test_the_arms_form_reads_two_reports_and_prints_the_analysis(cli: Cli, tmp_path: Path) -> None:
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    first.write_text(
        json.dumps({"case_runs": [_row("x", "A", plan_check=["bad"]), _row("y", "A")]}),
        encoding="utf-8",
    )
    second.write_text(json.dumps({"case_runs": [_row("x", "B"), _row("y", "B")]}), encoding="utf-8")

    result = cli("roadmap", "eval", "stage", "arms", str(first), str(second), "--json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert (payload["pairs"], payload["b_only"], payload["a_only"]) == (2, 1, 0)


def test_the_arm_option_refuses_arm_b_in_the_replay(cli: Cli) -> None:
    result = cli("roadmap", "eval", "stage", "--replay", "--arm", "B")

    assert result.exit_code == 1
    assert "--arm" in result.output


def test_the_first_plan_check_lists_the_rules_that_the_first_reply_breaks(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake, openspec: OpenSpecFake
) -> None:
    case = _live_case(cases, stage_repo)
    group = make_stage_proposal().groups[0]
    wide = make_stage_proposal(
        groups=[
            group.model_copy(update={"changes": [*group.changes, *(f"f{n}.md" for n in range(6))]})
        ]
    )
    model_fake.answer(wide, make_stage_proposal())

    run = run_case(case, _client(), stage_repo.clone)

    assert run.first_plan_check
    assert any("file" in line for line in run.first_plan_check)
