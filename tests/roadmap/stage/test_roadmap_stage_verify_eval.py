"""`devops roadmap eval verify`: the score of the verification pass on the golden set (#3153)."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
import time_machine
from pydantic_ai.messages import ModelResponse, TextPart

from devops_cli.ai.client import factory
from devops_cli.ai.client.models import AIClientError, AICredentialsError
from devops_cli.commands.roadmap_eval_verify import _review_model
from devops_cli.config import settings
from devops_cli.config.constants import CONST_ROADMAP_VERIFY_GOOD_RETURNING_CEILING
from devops_cli.roadmap.stage.stage_eval_cases import (
    CASES_DIRECTORY,
    NO_COMMIT,
    Defect,
    DefectType,
    GateName,
    Severity,
    StageCase,
    Verdict,
    load_cases,
)
from devops_cli.roadmap.stage.stage_toolbox import ToolboxModel
from devops_cli.roadmap.stage.stage_verify import (
    Finding,
    Locator,
    PlanPart,
    Verification,
    VerificationInput,
)
from devops_cli.roadmap.stage.stage_verify_eval import (
    CaseOutcome,
    VerifyScore,
    evaluate_cases,
    matched_defects,
    planned_verify_calls,
    render_verify,
    resumed_outcomes,
    verify_json,
)
from tests.support.builders import make_stage_proposal
from tests.support.fakes.model import ModelFake
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_stage import StageRepo
from tests.support.scripted_model import Script, call
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

if TYPE_CHECKING:
    from devops_cli.config.settings import AIConfig
    from devops_cli.roadmap.stage.stage import StageClient
    from tests.support.fakes.openspec import OpenSpecFake

pytestmark = pytest.mark.usefixtures("keyring_store", "openspec_fake")

Cli = Callable[..., Any]
SET = REPO_ROOT / CASES_DIRECTORY
SAMPLE_QUOTE = "return comments[:-1]"
FALSE_PREMISE_CASE = "3408-a-plan-restates-the-missing-path-rule"
PROMPT_PATH = "src/devops_cli/ai/tasks/roadmap_stage_verify.md"
DESIGN_QUOTE = "The existing `missing_path` type names a code change that needs a file the plan does not change"
PROMPT_QUOTE = (
    "`missing_path`: the plan names a file that does not exist and that no earlier group creates."
)


def _false_premise_case(cases: list[StageCase]) -> StageCase:
    return next(case for case in cases if case.name == FALSE_PREMISE_CASE)


def test_the_false_premise_case_quotes_the_plan_and_cites_the_prompt(
    cases: list[StageCase], tmp_path: Path
) -> None:
    case = _false_premise_case(cases)
    (defect,) = case.defects
    source = tmp_path / "source"
    (source / PROMPT_PATH).parent.mkdir(parents=True)
    (source / PROMPT_PATH).write_text(f"- {PROMPT_QUOTE}\n", encoding="utf-8")

    given = VerificationInput.of(
        number=case.issue,
        title=case.title,
        body=case.issue_body,
        plan=case.plan,
        source=source,
    )

    assert (defect.type, defect.gate) == (DefectType.FALSE_PREMISE, GateName.NONE)
    assert defect.evidence.splitlines() == [DESIGN_QUOTE, PROMPT_QUOTE]
    assert PROMPT_PATH in given.files
    assert given.contains(DESIGN_QUOTE)


def test_only_a_false_premise_finding_finds_the_defect_of_the_case(cases: list[StageCase]) -> None:
    case = _false_premise_case(cases)

    assert matched_defects(case.defects, []) == ()
    assert matched_defects(case.defects, [_finding(DefectType.MISSING_PATH)]) == ()
    assert matched_defects(case.defects, [_finding(DefectType.FALSE_PREMISE)]) == case.defects


def test_the_case_of_the_conflict_of_3225_holds_its_defect_and_its_stated_requirement(
    cases: list[StageCase],
) -> None:
    case = next(case for case in cases if case.pull == 3225)
    (defect,) = case.defects

    assert (defect.type, defect.gate) == (DefectType.SPEC_DELTA_WRONG, GateName.NONE)
    assert "The step chooses a tier per attempt from the ladder" in defect.where
    assert "states a behavior that a base requirement already states" in defect.problem
    assert defect.evidence == (
        "A run that ends on a failed model call (a `ModelAPIError` that is not a refused key) "
        "SHALL end as stopped, and the step SHALL reset the checkout."
    )


def _defect(kind: DefectType, severity: Severity = Severity.MAJOR) -> Defect:
    return Defect(
        type=kind,
        severity=severity,
        where="group 1",
        problem="The plan is wrong.",
        evidence="The review quoted it.",
        gate=GateName.NONE,
    )


def _finding(kind: DefectType) -> Finding:
    return Finding(
        type=kind,
        severity=Severity.MAJOR,
        where=Locator(part=PlanPart.TASKS, section="1"),
        problem="The plan is wrong.",
        quote=SAMPLE_QUOTE,
    )


@pytest.fixture(scope="module")
def cases() -> list[StageCase]:
    return load_cases(SET)


def _case(
    cases: list[StageCase], repo: StageRepo, name: str, defects: tuple[Defect, ...]
) -> StageCase:
    """A case about the sample repository at its head, whose plan cites its one source file."""
    base = next(case for case in cases if case.verdict is not Verdict.GOOD)
    return base.model_copy(
        update={
            "name": name,
            "issue": 1,
            "title": "fix(roadmap): the job drops a comment",
            "issue_body": "The job drops the last comment of a thread.",
            "change": "1-the-job-drops-a-comment",
            "base_commit": repo.git("rev-parse", "HEAD"),
            "verdict": Verdict.NEEDS_FIX if defects else Verdict.GOOD,
            "defects": defects,
            "plan": make_stage_proposal().model_dump(mode="json"),
        }
    )


def _write_set(tmp_path: Path, *written: StageCase) -> Path:
    folder = tmp_path / "set"
    for case in written:
        target = folder / case.name
        target.mkdir(parents=True)
        meta = case.model_dump(mode="json", exclude={"name", "issue_body", "plan", "facts"})
        (target / "case.json").write_text(json.dumps(meta), encoding="utf-8")
        (target / "issue.txt").write_text(case.issue_body, encoding="utf-8")
        (target / "plan.json").write_text(json.dumps(case.plan), encoding="utf-8")
        (target / "facts.json").write_text(case.facts.model_dump_json(), encoding="utf-8")
    return folder


def _client(fake: ModelFake) -> StageClient:
    return cast("StageClient", fake.checking_replies())


def _evaluate(run: list[StageCase], fake: ModelFake, repo: StageRepo) -> VerifyScore:
    return evaluate_cases("m-1", run, _client(fake), repo.clone, toolbox=ToolboxModel(fake))


# ── The match ─────────────────────────────────────────────────────────────────


def test_a_finding_matches_one_defect_of_its_type() -> None:
    defects = (
        _defect(DefectType.FALSE_PREMISE),
        _defect(DefectType.FALSE_PREMISE),
        _defect(DefectType.MISSING_PATH),
    )

    found = matched_defects(defects, [_finding(DefectType.FALSE_PREMISE)])

    assert found == (defects[0],)


def test_a_finding_matches_the_most_serious_defect_of_its_type_first() -> None:
    minor = _defect(DefectType.OTHER, Severity.MINOR)
    blocker = _defect(DefectType.OTHER, Severity.BLOCKER)

    assert matched_defects((minor, blocker), [_finding(DefectType.OTHER)]) == (blocker,)


def test_a_finding_of_a_type_the_plan_lacks_matches_nothing() -> None:
    assert matched_defects((_defect(DefectType.OTHER),), [_finding(DefectType.TASK_ORDER)]) == ()


# ── The run ───────────────────────────────────────────────────────────────────


def test_the_score_counts_recall_by_type_and_the_findings_on_good_plans(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    bad = _case(
        cases,
        stage_repo,
        "bad",
        (
            _defect(DefectType.FALSE_PREMISE, Severity.BLOCKER),
            _defect(DefectType.FALSE_PREMISE, Severity.MINOR),
            _defect(DefectType.MISSING_PATH, Severity.MAJOR),
        ),
    )
    good = _case(cases, stage_repo, "good-one", ())
    model_fake.answer(
        Verification(findings=[_finding(DefectType.FALSE_PREMISE)]),
        Verification(findings=[_finding(DefectType.MISSING_PATH), _finding(DefectType.OTHER)]),
    )

    score = _evaluate([bad, good], model_fake, stage_repo)

    rows = {row.type: (row.labeled, row.found) for row in score.rows}
    assert rows[DefectType.FALSE_PREMISE] == (2, 1)
    assert rows[DefectType.MISSING_PATH] == (1, 0)
    assert (score.labeled, score.found, score.serious_labeled, score.serious_found) == (3, 1, 2, 1)
    assert (score.good_cases, score.good_findings, score.good_returning) == (1, 2, 2)
    assert score.failed == 0


def test_the_verifier_gets_the_cited_file_of_the_checkout_of_the_case(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    model_fake.answer(Verification())

    _evaluate([case], model_fake, stage_repo)

    request = json.loads(model_fake.calls[0].prompt)
    assert SAMPLE_QUOTE in request["files"]["src/devops_cli/sample.py"]
    assert request["body"] == "The job drops the last comment of a thread."


def test_a_failed_call_counts_as_no_defect_found_and_the_other_cases_run(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    first = _case(cases, stage_repo, "a-first", (_defect(DefectType.OTHER),))
    second = _case(cases, stage_repo, "b-second", (_defect(DefectType.OTHER),))
    model_fake.answer(
        AIClientError("The model failed."), Verification(findings=[_finding(DefectType.OTHER)])
    )

    score = _evaluate([first, second], model_fake, stage_repo)

    assert (score.failed, score.labeled, score.found) == (1, 2, 1)


def test_a_failed_case_records_its_stop_reason(
    cases: list[StageCase], stage_repo: StageRepo
) -> None:
    """A case whose review stops with the text reply that pydantic-ai refuses ends as failed, and
    the report holds the typed reason of its stop (#3717)."""
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    script = Script(ModelResponse(parts=[TextPart("No findings.")]))

    score = evaluate_cases(
        "m-1", [case], _client(ModelFake()), stage_repo.clone, toolbox=ToolboxModel(script.model())
    )

    assert (score.failed, [outcome.reason for outcome in score.cases]) == (1, ["text_reply"])
    report = json.loads(verify_json(score, gateway="http://gateway.example.com", taken="now"))
    assert report["cases"][0]["reason"] == "text_reply"
    text = render_verify(score, gateway="http://gateway.example.com")
    assert any("bad" in line and "text_reply" in line for line in text.splitlines())


def test_rejected_credentials_stop_the_run(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    model_fake.route(lambda _: True, AICredentialsError("rejected"))

    with pytest.raises(AICredentialsError, match="rejected"):
        _evaluate([case], model_fake, stage_repo)


class _Stop(BaseException):
    """A stop of the process in the middle of a case, such as an interrupt."""


def _named(cases: list[StageCase], repo: StageRepo, *names: str) -> list[StageCase]:
    """One case for each name, each with one defect and its name as its issue body, so a test
    knows the case of a model call from its request."""
    return [
        _case(cases, repo, name, (_defect(DefectType.OTHER),)).model_copy(
            update={"issue_body": name}
        )
        for name in names
    ]


def test_a_stop_in_the_third_case_keeps_the_two_cases_that_ended(
    cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    run = _named(cases, stage_repo, "a-first", "b-second", "c-third")

    def stop(_prompt: str) -> Verification:
        raise _Stop

    model_fake.answer(Verification(findings=[_finding(DefectType.OTHER)]), Verification(), stop)
    stored: list[VerifyScore] = []

    with pytest.RaisesGroup(_Stop, allow_unwrapped=True, flatten_subgroups=True):
        evaluate_cases(
            "m-1",
            run,
            _client(model_fake),
            stage_repo.clone,
            toolbox=ToolboxModel(model_fake),
            store=stored.append,
        )

    assert [[case.name for case in score.cases] for score in stored] == [
        [],
        ["a-first"],
        ["a-first", "b-second"],
    ]
    assert (stored[-1].labeled, stored[-1].found, stored[-1].failed) == (2, 1, 0)


# ── The command ───────────────────────────────────────────────────────────────


def _verify(cli: Cli, *args: str) -> Any:
    return cli("roadmap", "eval", "verify", *args)


def _stored(output: str) -> dict[str, Any]:
    path = output.split("Stored the report in ")[1].split(".json")[0] + ".json"
    return cast("dict[str, Any]", json.loads(Path(path.strip()).read_text(encoding="utf-8")))


def test_the_group_lists_the_verify_command(cli: Cli) -> None:
    result = cli("roadmap", "eval", "--help")

    assert result.exit_code == 0
    assert "verify" in result.output


def test_a_run_prints_the_recall_and_the_findings_on_good_plans_and_stores_the_score(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
) -> None:
    bad = _case(cases, stage_repo, "bad", (_defect(DefectType.FALSE_PREMISE),))
    good = _case(cases, stage_repo, "good-one", ())
    folder = _write_set(tmp_path, bad, good)
    model_fake.answer(
        Verification(findings=[_finding(DefectType.FALSE_PREMISE)]),
        Verification(findings=[_finding(DefectType.OTHER)]),
    )

    result = _verify(
        cli, "--cases", str(folder), "--source", str(stage_repo.clone), "--model", "m-1"
    )

    assert result.exit_code == 0, result.output
    assert "the verification model m-1" in result.output
    assert "Recall of the labeled defects: 1 of 1 (100%)" in result.output
    assert "Findings on the good plans: 1 on 1 plan(s)" in result.output
    report = _stored(result.output)
    assert (report["model"], report["labeled"], report["found"], report["good_findings"]) == (
        "m-1",
        1,
        1,
        1,
    )
    assert report["cases"][0]["findings"][0]["type"] == "false_premise"
    assert ".data" in result.output


def test_a_run_with_json_prints_the_report(
    cli: Cli, tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    folder = _write_set(tmp_path, _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),)))
    model_fake.answer(Verification())

    result = _verify(cli, "--cases", str(folder), "--source", str(stage_repo.clone), "--json")

    assert result.exit_code == 0, result.output
    assert '"found": 0' in result.output


def test_a_run_with_a_failed_call_exits_1_after_the_other_cases(
    cli: Cli, tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    first = _case(cases, stage_repo, "a-first", (_defect(DefectType.OTHER),))
    second = _case(cases, stage_repo, "b-second", (_defect(DefectType.OTHER),))
    folder = _write_set(tmp_path, first, second)
    model_fake.answer(AIClientError("The model failed."), Verification())

    result = _verify(cli, "--cases", str(folder), "--source", str(stage_repo.clone))

    assert result.exit_code == 1
    assert "1 case(s) could not run" in result.output
    assert model_fake.call_count == 2


def _run_set(cli: Cli, repo: StageRepo, folder: Path, *args: str) -> Any:
    """`devops roadmap eval verify` on the set in `folder`, with the commits of `repo`."""
    return _verify(cli, "--cases", str(folder), "--source", str(repo.clone), *args)


def _reports(data_dir: Path) -> list[Path]:
    return sorted((data_dir / "roadmap_eval" / "verify").glob("*.json"))


def _read(path: Path) -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(path.read_text(encoding="utf-8")))


def _bodies(fake: ModelFake) -> list[str]:
    return [json.loads(sent.prompt)["body"] for sent in fake.calls]


def test_the_report_holds_a_case_with_its_findings_when_the_case_ends(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first", "b-second"))
    seen: list[dict[str, Any]] = []

    def second(_prompt: str) -> Verification:
        seen.extend(_read(path) for path in _reports(isolate_data_dir))
        return Verification()

    model_fake.answer(Verification(findings=[_finding(DefectType.OTHER)]), second)

    result = _run_set(cli, stage_repo, folder)

    assert result.exit_code == 0, result.output
    (report,) = seen
    assert [case["name"] for case in report["cases"]] == ["a-first"]
    assert report["cases"][0]["findings"][0]["type"] == "other"
    assert f"each case to {_reports(isolate_data_dir)[0]}" in result.output


@time_machine.travel(datetime(2026, 11, 11, 3, 32, 13, tzinfo=UTC), tick=False)
def test_two_runs_that_start_in_one_second_keep_their_cases_in_two_reports(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    """The second run starts and writes its report on its own thread while the first run waits
    for its model, as two processes with their own `--case` options do (#4488)."""
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first", "b-second"))
    other: list[Any] = []

    def first(_prompt: str) -> Verification:
        second = threading.Thread(
            target=lambda: other.append(_run_set(cli, stage_repo, folder, "--case", "b-second"))
        )
        second.start()
        second.join(timeout=THREAD_HANDOFF_BOUND_SECONDS)
        return Verification(findings=[_finding(DefectType.OTHER)])

    model_fake.answer(first, Verification())

    result = _run_set(cli, stage_repo, folder, "--case", "a-first")

    assert (result.exit_code, other[0].exit_code) == (0, 0), result.output + other[0].output
    held = [[case["name"] for case in _read(path)["cases"]] for path in _reports(isolate_data_dir)]
    assert sorted(held) == [["a-first"], ["b-second"]]


def test_a_resumed_run_runs_only_the_failed_and_the_missing_cases_and_updates_the_report(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    first, second, third, fourth = _named(
        cases, stage_repo, "a-first", "b-second", "c-third", "d-fourth"
    )
    folder = _write_set(tmp_path, first, second, third)
    model_fake.answer(
        Verification(findings=[_finding(DefectType.OTHER)]),
        Verification(),
        AIClientError("The model failed."),
    )
    assert _run_set(cli, stage_repo, folder, "--model", "m-1").exit_code == 1
    (path,) = _reports(isolate_data_dir)
    before = _read(path)["cases"]
    _write_set(tmp_path, fourth)
    model_fake.reset()
    model_fake.answer(Verification(findings=[_finding(DefectType.OTHER)]))

    result = _run_set(cli, stage_repo, folder, "--model", "m-1", "--resume", str(path))

    assert result.exit_code == 0, result.output
    assert _bodies(model_fake) == ["c-third", "d-fourth"]
    report = _read(path)
    assert [case["name"] for case in report["cases"]] == [
        "a-first",
        "b-second",
        "c-third",
        "d-fourth",
    ]
    assert report["cases"][:2] == before[:2]
    assert (report["labeled"], report["found"], report["failed"]) == (4, 3, 0)
    assert _reports(isolate_data_dir) == [path]
    assert "Recall of the labeled defects: 3 of 4 (75%)" in result.output


def test_a_resumed_run_keeps_the_cases_of_the_report_that_the_selection_lacks(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first", "b-second"))
    model_fake.answer(Verification(findings=[_finding(DefectType.OTHER)]))
    assert _run_set(cli, stage_repo, folder, "--case", "a-first").exit_code == 0
    (path,) = _reports(isolate_data_dir)
    model_fake.reset()
    model_fake.answer(Verification())

    result = _run_set(cli, stage_repo, folder, "--case", "b-second", "--resume", str(path))

    assert result.exit_code == 0, result.output
    assert _bodies(model_fake) == ["b-second"]
    assert [case["name"] for case in _read(path)["cases"]] == ["a-first", "b-second"]


def test_rejected_credentials_on_the_second_case_keep_the_first_case_in_the_report(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first", "b-second", "c-third"))
    model_fake.answer(Verification(), AICredentialsError("rejected"))

    result = _run_set(cli, stage_repo, folder)

    assert result.exit_code != 0
    (path,) = _reports(isolate_data_dir)
    assert [case["name"] for case in _read(path)["cases"]] == ["a-first"]
    assert model_fake.call_count == 2


def test_a_resume_of_a_report_of_another_model_exits_1_and_makes_no_call(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first"))
    model_fake.answer(Verification())
    assert _run_set(cli, stage_repo, folder, "--model", "m-1").exit_code == 0
    (path,) = _reports(isolate_data_dir)
    model_fake.reset()

    result = _run_set(cli, stage_repo, folder, "--model", "m-2", "--resume", str(path))

    assert result.exit_code == 1
    assert "m-1" in result.output
    assert "m-2" in result.output
    assert model_fake.call_count == 0


def test_a_resume_of_a_report_with_a_case_that_the_set_lacks_exits_1_and_names_it(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first"))
    model_fake.answer(Verification())
    assert _run_set(cli, stage_repo, folder).exit_code == 0
    (path,) = _reports(isolate_data_dir)
    other = _write_set(tmp_path / "other", *_named(cases, stage_repo, "b-second"))
    model_fake.reset()

    result = _run_set(cli, stage_repo, other, "--resume", str(path))

    assert result.exit_code == 1
    assert "a-first" in result.output
    assert model_fake.call_count == 0


def test_a_resume_of_a_file_that_is_not_a_report_exits_1(
    cli: Cli, tmp_path: Path, model_fake: ModelFake
) -> None:
    path = tmp_path / "report.json"
    path.write_text('{"cases": []}', encoding="utf-8")

    result = _verify(cli, "--resume", str(path), "--dry-run")

    assert result.exit_code == 1
    assert str(path) in result.output
    assert model_fake.call_count == 0


def test_the_dry_run_of_a_resume_lists_only_the_cases_that_would_run(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
    isolate_data_dir: Path,
) -> None:
    folder = _write_set(tmp_path, *_named(cases, stage_repo, "a-first", "b-second"))
    model_fake.answer(Verification())
    assert _run_set(cli, stage_repo, folder, "--case", "a-first").exit_code == 0
    (path,) = _reports(isolate_data_dir)
    model_fake.reset()

    result = _run_set(cli, stage_repo, folder, "--resume", str(path), "--dry-run")

    assert result.exit_code == 0, result.output
    assert "verifies 1 case(s)" in result.output
    assert "verification of the case b-second" in result.output
    assert "verification of the case a-first" not in result.output
    assert model_fake.call_count == 0


def test_the_dry_run_makes_no_model_call_and_names_the_case(
    cli: Cli, model_fake: ModelFake, cases: list[StageCase]
) -> None:
    result = _verify(cli, "--dry-run", "--case", cases[0].name)

    assert result.exit_code == 0, result.output
    assert f"verification of the case {cases[0].name}" in result.output
    assert "Dry run: no request was made." in result.output
    assert model_fake.call_count == 0


def _set_with_a_case_that_holds_no_commit(
    tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo
) -> Path:
    """A set of one case with a commit, `bad`, and one case that holds none, `a-no-commit`."""
    bad = _case(cases, stage_repo, "bad", (_defect(DefectType.FALSE_PREMISE),))
    unmerged = _case(cases, stage_repo, "a-no-commit", (_defect(DefectType.MISSING_PATH),))
    return _write_set(tmp_path, bad, unmerged.model_copy(update={"base_commit": NO_COMMIT}))


def test_a_run_leaves_out_a_case_that_holds_no_commit_and_names_it_and_exits_0(
    cli: Cli, tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    folder = _set_with_a_case_that_holds_no_commit(tmp_path, cases, stage_repo)
    model_fake.answer(Verification(findings=[_finding(DefectType.FALSE_PREMISE)]))

    result = _verify(cli, "--cases", str(folder), "--source", str(stage_repo.clone))

    assert result.exit_code == 0, result.output
    assert "Left out of the run, as they hold no commit to check out: a-no-commit." in result.output
    assert "Recall of the labeled defects: 1 of 1 (100%)" in result.output
    report = _stored(result.output)
    assert (report["left_out"], report["labeled"], len(report["cases"])) == (["a-no-commit"], 1, 1)
    assert model_fake.call_count == 1


def test_a_run_that_leaves_out_no_case_has_an_empty_list(
    cli: Cli, tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    folder = _write_set(tmp_path, _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),)))
    model_fake.answer(Verification())

    result = _verify(cli, "--cases", str(folder), "--source", str(stage_repo.clone))

    assert result.exit_code == 0, result.output
    assert "Left out" not in result.output
    assert _stored(result.output)["left_out"] == []


def test_the_dry_run_lists_the_runs_of_the_cases_with_a_commit_and_names_the_others(
    cli: Cli, tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    folder = _set_with_a_case_that_holds_no_commit(tmp_path, cases, stage_repo)

    result = _verify(cli, "--dry-run", "--cases", str(folder))

    assert result.exit_code == 0, result.output
    assert "verifies 1 case(s)" in result.output
    assert "verification of the case bad" in result.output
    assert "verification of the case a-no-commit" not in result.output
    assert "Left out of the run, as they hold no commit to check out: a-no-commit." in result.output
    assert model_fake.call_count == 0


def test_a_selection_of_cases_that_hold_no_commit_exits_1_and_names_them(
    cli: Cli, tmp_path: Path, cases: list[StageCase], stage_repo: StageRepo, model_fake: ModelFake
) -> None:
    folder = _set_with_a_case_that_holds_no_commit(tmp_path, cases, stage_repo)

    result = _verify(cli, "--cases", str(folder), "--case", "a-no-commit")

    assert result.exit_code == 1
    assert "a-no-commit" in result.output
    assert model_fake.call_count == 0


def test_the_golden_set_leaves_out_exactly_the_cases_that_read_no_commit(
    cli: Cli, cases: list[StageCase]
) -> None:
    unmerged = [case.name for case in cases if not case.has_commit]

    result = _verify(cli, "--dry-run")

    assert result.exit_code == 0, result.output
    assert f"verifies {len(cases) - len(unmerged)} case(s)" in result.output
    assert unmerged
    assert f"hold no commit to check out: {', '.join(unmerged)}." in result.output


def test_an_unknown_case_exits_1_and_names_it(cli: Cli) -> None:
    result = _verify(cli, "--case", "no-such-case")

    assert result.exit_code == 1
    assert "no-such-case" in result.output


def test_the_run_reads_the_checkout_of_each_case_with_the_read_tools(
    cases: list[StageCase], stage_repo: StageRepo
) -> None:
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    script = Script(call("read_file", path="src/devops_cli/sample.py"), Verification())

    score = evaluate_cases(
        "m-1",
        [case],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(script.model()),
    )

    assert (score.failed, SAMPLE_QUOTE in script.tool_returns()[0]) == (0, True)


def test_read_spec_of_the_run_answers_from_the_spec(
    cases: list[StageCase], stage_repo: StageRepo, openspec_fake: OpenSpecFake
) -> None:
    openspec_fake.script(
        ("list", "--specs", "--json"), 0, json.dumps({"specs": [{"id": "sample"}]})
    )
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    script = Script(call("read_spec"), Verification())

    score = evaluate_cases(
        "m-1",
        [case],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(script.model()),
    )

    (answer,) = script.tool_returns()
    assert (score.failed, answer) == (0, "sample")


def test_the_run_takes_its_window_from_the_task_stage_review(
    cases: list[StageCase], stage_repo: StageRepo, config: Callable[..., Path]
) -> None:
    window = 12_000
    config(
        ai={
            "tasks": {
                "stage": {"context_window": 262_144},
                "stage_review": {"context_window": window},
            }
        }
    )
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    filler = " ".join(f"word{number}" for number in range(window))
    script = Script(call("search_code", text=filler), Verification())

    evaluate_cases(
        "m-1", [case], _client(ModelFake()), stage_repo.clone, toolbox=ToolboxModel(script.model())
    )

    request = json.loads(script.prompt())
    assert (request["files"], bool(script.tools_offered[0]), script.tools_offered[1]) == (
        {},
        True,
        [],
    )


def test_the_model_option_keeps_the_rest_of_the_stage_review_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolved: list[AIConfig] = []
    monkeypatch.setattr(
        factory,
        "get_task_model",
        lambda task, *, settings: resolved.append(settings.ai.for_task(task)),
    )
    base = settings.load_settings()
    task = settings.AITaskOverride(provider="gateway", model="configured", temperature=0.25)
    tasks = base.ai.tasks.model_copy(update={"stage_review": task})
    chosen = base.model_copy(
        update={"ai": base.ai.model_copy(update={"provider": "ollama", "tasks": tasks})}
    )

    _review_model(chosen, "m-1")

    (config,) = resolved
    assert (config.model, config.provider, config.temperature) == ("m-1", "gateway", 0.25)


def test_a_run_states_the_recall_floor_of_the_blocker_and_major_defects(
    cli: Cli,
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
    model_fake: ModelFake,
) -> None:
    bad = _case(cases, stage_repo, "bad", (_defect(DefectType.FALSE_PREMISE, Severity.BLOCKER),))
    folder = _write_set(tmp_path, bad)
    model_fake.answer(Verification(findings=[_finding(DefectType.FALSE_PREMISE)]))

    result = _verify(
        cli, "--cases", str(folder), "--source", str(stage_repo.clone), "--model", "m-1"
    )

    assert result.exit_code == 0, result.output
    assert (
        "Floor of the blocker and major defects: 90%. The recall of 100% reaches it."
        in result.output
    )


def _good_report(*returning: int) -> str:
    """The report of a run on one good plan for each count of `returning` findings."""
    cases = tuple(
        CaseOutcome(f"good-{number}", True, 0, 0, returning=count)
        for number, count in enumerate(returning)
    )
    score = VerifyScore("m-1", (), 0, 0, cases)
    return render_verify(score, gateway="https://gateway.example.com")


def test_the_report_gates_good_returning() -> None:
    """The report states the ceiling of the findings that return a good plan, as a mean for each
    good plan, next to the recall floor (#5411): a mean above the ceiling gives the missed line."""
    ceiling = CONST_ROADMAP_VERIFY_GOOD_RETURNING_CEILING
    over = int(ceiling) + 1
    head = f"Ceiling of the findings that return a good plan: {ceiling:.2f} for each good plan."

    missed = _good_report(over, over)
    met = _good_report(0, 0)

    assert f"{head} The mean of {over:.2f} is above it." in missed
    assert f"{head} The mean of 0.00 does not pass it." in met
    assert "the ceiling is not scored" in _good_report()
    assert missed.index("Floor of the blocker") < missed.index("Ceiling of the findings")


def test_the_json_report_holds_the_mean_of_the_findings_that_return_a_good_plan() -> None:
    """The JSON report holds the mean of the findings that return a good plan as
    `good_returning_mean`, and null for a run that verified no good plan (#5411). A bad plan does
    not count."""
    cases = (
        CaseOutcome("good-1", True, 0, 0, returning=1),
        CaseOutcome("good-2", True, 0, 0, returning=2),
        CaseOutcome("bad-1", False, 1, 1, returning=4),
    )
    taken = "2026-11-13T00:00:00+00:00"

    scored = json.loads(
        verify_json(
            VerifyScore("m-1", (), 1, 1, cases), gateway="https://gateway.example.com", taken=taken
        )
    )
    unscored = json.loads(
        verify_json(
            VerifyScore("m-1", (), 1, 1, cases[2:]),
            gateway="https://gateway.example.com",
            taken=taken,
        )
    )

    assert scored["good_returning_mean"] == 1.5
    assert unscored["good_returning_mean"] is None


def test_the_dry_run_names_an_agent_run_for_each_case() -> None:
    planned = planned_verify_calls(load_cases()[:2], "https://gateway.example.com")

    assert (len(planned), all("agent run" in call.repeat for call in planned)) == (2, True)


def test_the_replay_of_the_case_of_3225_returns_the_plan_for_its_conflict(
    cases: list[StageCase], stage_repo: StageRepo, openspec_fake: OpenSpecFake
) -> None:
    case = next(c for c in cases if c.pull == 3225)
    (defect,) = case.defects
    statement = defect.evidence
    req_name = "A failed model call ends the step stopped"
    spec_text = (
        "# roadmap-implement-step Specification\n\n"
        "## Purpose\n"
        "What devops roadmap implement reads.\n\n"
        "## Requirements\n\n"
        f"### Requirement: {req_name}\n"
        f"{statement}\n\n"
        "#### Scenario: A model call fails\n"
        "- **WHEN** model fails\n"
        "- **THEN** step reports stopped\n"
    )
    stage_repo.track({"openspec/specs/roadmap-implement-step/spec.md": spec_text})
    openspec_fake.script(
        ("list", "--specs", "--json"), 0, json.dumps({"specs": [{"id": "roadmap-implement-step"}]})
    )
    commit = stage_repo.git("rev-parse", "HEAD")
    replay = case.model_copy(
        update={
            "base_commit": commit,
            "issue_body": f"The issue cites `{req_name}`.",
        }
    )
    finding = Finding(
        type=DefectType.SPEC_DELTA_WRONG,
        severity=Severity.MAJOR,
        where=Locator(part=PlanPart.SPEC, capability="roadmap-implement-step", section=req_name),
        problem="The plan adds a requirement that states a base requirement.",
        quote=statement,
    )
    script = Script(Verification(findings=[finding]))

    score = evaluate_cases(
        "m-1",
        [replay],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(script.model()),
    )

    request = json.loads(script.prompt())
    assert statement in request["requirements"]
    assert score.cases[0].returning == 1


def _read_reset_error() -> Any:
    from pydantic_ai.exceptions import ModelConnectionError

    err = ModelConnectionError("m-1", "Connection reset by peer", phase="read")
    err.__cause__ = ConnectionResetError(104, "Connection reset by peer")
    return err


def test_verify_eval_report_records_completed_model_calls(
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
) -> None:
    """Completed model calls before a read failure are saved with call_index and result (#5527)."""
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    script = Script(call("read_file", path="src/devops_cli/sample.py"), _read_reset_error())
    report_path = tmp_path / "report.json"

    score = evaluate_cases(
        "m-1",
        [case],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(script.model()),
        store=lambda ended: report_path.write_text(
            verify_json(ended, gateway="http://gateway.example.com", taken="2026-11-29T00:00:00Z"),
            encoding="utf-8",
        ),
    )

    assert score.failed == 1
    case_entry = _read(report_path)["cases"][0]
    assert len(case_entry["calls"]) == 1
    assert case_entry["calls"][0]["call_index"] == 1
    assert case_entry["calls"][0]["result"]["parts"][0]["tool_name"] == "read_file"


def test_verify_eval_resume_starts_at_first_unrecorded_model_call(
    tmp_path: Path,
    cases: list[StageCase],
    stage_repo: StageRepo,
) -> None:
    """Resuming a failed case starts at the first unrecorded model call without re-sending call 1 (#5527)."""
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    initial_script = Script(call("read_file", path="src/devops_cli/sample.py"), _read_reset_error())
    report_path = tmp_path / "report.json"

    first_score = evaluate_cases(
        "m-1",
        [case],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(initial_script.model()),
        store=lambda ended: report_path.write_text(
            verify_json(ended, gateway="http://gateway.example.com", taken="2026-11-29T00:00:00Z"),
            encoding="utf-8",
        ),
    )
    assert first_score.failed == 1

    resume_script = Script(Verification(findings=[_finding(DefectType.OTHER)]))
    resumed = evaluate_cases(
        "m-1",
        [case],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(resume_script.model()),
        done=resumed_outcomes(report_path, "m-1"),
        store=lambda ended: report_path.write_text(
            verify_json(ended, gateway="http://gateway.example.com", taken="2026-11-29T00:00:00Z"),
            encoding="utf-8",
        ),
    )

    assert resumed.failed == 0
    assert len(resume_script.seen) == 1
    assert len(resume_script.seen[0]) == 3
    assert any(
        isinstance(part.content, str) and SAMPLE_QUOTE in part.content
        for part in resume_script.seen[0][-1].parts
    )
    report = _read(report_path)
    assert (report["failed"], report["found"]) == (0, 1)
    assert [entry["call_index"] for entry in report["cases"][0]["calls"]] == [1, 2]


def test_verify_eval_read_reset_names_phase_cause_and_call_index(
    cases: list[StageCase], stage_repo: StageRepo
) -> None:
    """A read-phase connection reset on call 3 names ModelConnectionError, phase read, ConnectionResetError, and call 3 (#5527)."""
    case = _case(cases, stage_repo, "bad", (_defect(DefectType.OTHER),))
    script = Script(
        call("read_file", path="src/devops_cli/sample.py"),
        call("search_code", text="def"),
        _read_reset_error(),
    )

    score = evaluate_cases(
        "m-1",
        [case],
        _client(ModelFake()),
        stage_repo.clone,
        toolbox=ToolboxModel(script.model()),
    )

    error = score.cases[0].error
    for expected in ("ModelConnectionError", "phase read", "ConnectionResetError", "call 3"):
        assert expected in error
