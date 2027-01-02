"""A refine round logs one result line for each item of its round, and the review of the
proposal for an item that a bot opened logs one line for each model call (#4845)."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior

from devops_cli.ai.client.models import AIClientError, AICredentialsError, AIKeySpendLimitError
from devops_cli.exceptions import RoadmapRefineError
from devops_cli.roadmap.refine.refine import QuestionAnswer, RefinementProposal
from devops_cli.roadmap.stage.stage_eval_cases import DefectType, Severity
from devops_cli.roadmap.stage.stage_verify import Finding, Locator, PlanPart, Verification
from devops_cli.roadmap.stores.store import ItemField, RefineRecordKey
from tests.support.fakes.model import ModelAnswer
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_refine import (
    READY,
    REPO,
    run_refine_adapter,
    seed_item,
    seed_new_items,
)
from tests.support.roadmap_stage import STAGE_NAME

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from tests.support.fakes.model import ModelFake
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store", "app_slug")

FALSE_PREMISE = Finding(
    type=DefectType.FALSE_PREMISE,
    severity=Severity.MAJOR,
    where=Locator(part=PlanPart.PROPOSAL, section="problem_statement"),
    problem="The issue does not say that the item needs a design.",
    quote=READY.problem_statement,
)
# A fact that no source answers, and a body with a question that no answer names.
OPEN_FACT = QuestionAnswer(question="Where is the sample function?", answer="?", kind="fact")
BODY_QUESTION = "Body\n\n## Key questions\n- *Which store holds the record?*\n"


def _document(prompt: str) -> dict[str, Any]:
    """The request document of a prompt, or an empty one for a prompt that is no JSON object."""
    try:
        document = json.loads(prompt)
    except ValueError:
        return {}
    return document if isinstance(document, dict) else {}


def _about(number: int) -> Callable[[str], bool]:
    """The prompts of the requests about item `number`."""
    return lambda prompt: _document(prompt).get("number") == number


def _is_review(prompt: str) -> bool:
    """A request of the review holds the key `plan`, and a request of refine never does."""
    return "plan" in _document(prompt)


def _seed_of_a_bot(store: InMemoryRoadmapStore) -> int:
    store.seed_visibility(is_private=True)
    return store.seed_issue(
        "feat(roadmap): a report",
        body="Make a report.",
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P1-High"},
        author_login=STAGE_NAME,
        author_association="CONTRIBUTOR",
    )


def _form_check_failure(*, open_question: bool = False) -> RefinementProposal:
    """A proposal whose first criterion has an empty `then`, and, with `open_question`, a fact
    that no source answers, so its job failure holds a form check beside an open question
    (#6327)."""
    (criterion,) = READY.acceptance_criteria
    proposal = READY.model_copy(
        update={"acceptance_criteria": [criterion.model_copy(update={"then": ""})]}
    )
    if not open_question:
        return proposal
    return proposal.model_copy(update={"key_questions": [OPEN_FACT]})


def test_a_form_check_failure_writes_its_class_and_its_parts_on_the_result_line(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A refine attempt whose job failure holds a form check writes the class `form_check` and
    each failed part of the criterion as a name of its result line (#6327)."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    model_fake.answer(_form_check_failure())

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    assert (line["result"], line["class"], line["failed_1"]) == (
        "retry",
        "form_check",
        "acceptance_criteria.0.then",
    )


def test_a_form_check_beside_an_open_question_writes_the_class_form_check(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failure that holds a form check beside an open question is still a form check failure,
    so its line writes no `class=none` (#6327)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_form_check_failure(open_question=True))

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    item = store.item(number)
    assert item is not None
    assert item.job_record.get(RefineRecordKey.FAILED_CHECK) == (
        "acceptance_criteria,missing_source"
    )
    assert (line["result"], line["class"], line["failed_1"]) == (
        "retry",
        "form_check",
        "acceptance_criteria.0.then",
    )


def test_a_form_check_failure_records_the_same_class_in_the_job_record(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The class that the result line writes is also in the job record (#10219)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(_form_check_failure())

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    item = store.item(number)
    assert item is not None
    assert (line["class"], item.job_record.get(RefineRecordKey.FAILURE_CLASS)) == (
        "form_check",
        "form_check",
    )


def _no_source(store: InMemoryRoadmapStore, model_fake: ModelFake) -> None:
    """A fact of the proposal that no source answers."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    model_fake.answer(READY.model_copy(update={"key_questions": [OPEN_FACT]}))


def _no_answer(store: InMemoryRoadmapStore, model_fake: ModelFake) -> None:
    """A question of the body that no answer of the proposal names."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High", body=BODY_QUESTION)
    model_fake.answer(READY)


def _stopped_investigation(store: InMemoryRoadmapStore, model_fake: ModelFake) -> None:
    """An investigation that ends with no proposal while a fact stays open."""
    _no_source(store, model_fake)
    model_fake.route(
        lambda prompt: "open_questions" in prompt,
        UnexpectedModelBehavior("Exceeded maximum output retries (2)"),
    )


def _refusal_of_the_review(store: InMemoryRoadmapStore, model_fake: ModelFake) -> None:
    """A review that refuses the ready proposal for an item that a bot opened."""
    _seed_of_a_bot(store)
    model_fake.route(_is_review, Verification(findings=[FALSE_PREMISE]))
    model_fake.answer(READY)


def _form_check_and_no_source(store: InMemoryRoadmapStore, model_fake: ModelFake) -> None:
    """A criterion with an empty `then` beside a fact that no source answers."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    model_fake.answer(_form_check_failure(open_question=True))


@pytest.mark.parametrize(
    ("fails", "failure_class", "names"),
    [
        (_no_source, "none", {"failed_1": "missing_source"}),
        (_no_answer, "none", {"failed_1": "unanswered_question"}),
        (
            _stopped_investigation,
            "none",
            {"failed_1": "investigation_stopped", "failed_2": "missing_source"},
        ),
        (_refusal_of_the_review, "none", {"failed_1": "judge_refused"}),
        (
            _form_check_and_no_source,
            "form_check",
            {"failed_1": "acceptance_criteria.0.then", "failed_2": "missing_source"},
        ),
    ],
)
def test_a_job_failure_names_each_failed_check_on_the_result_line(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
    fails: Callable[[InMemoryRoadmapStore, ModelFake], None],
    failure_class: str,
    names: dict[str, str],
) -> None:
    """A round whose job failed writes the fixed name of each failed check on its result line, so
    a query can count the failed attempts by their check. A check that is no form check has no
    class of the failure taxonomy, so its line keeps `class=none` (#8176)."""
    fails(store, model_fake)

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    (line,) = (each for each in result_fields(caplog) if each["job"] == "refine")
    assert (
        line["result"],
        line["success"],
        line["class"],
        {key: value for key, value in line.items() if key.startswith("failed_")},
    ) == ("retry", "false", failure_class, names)


def test_a_round_logs_the_next_step_of_each_item_and_the_class_of_a_failed_model_call(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    first, second = seed_new_items(store, ("P1-High", "P2-Medium"))
    model_fake.route_error(_about(second), AIClientError("The provider is down."))
    model_fake.answer(READY)

    with caplog.at_level(logging.INFO), pytest.raises(RoadmapRefineError) as raised:
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    assert list(raised.value.failed_items) == [second]
    lines = [line for line in result_fields(caplog) if line["job"] == "refine"]
    # The context size follows the text of the instructions, so the test holds no number for it.
    before, after = lines[0].pop("context_before"), lines[0].pop("context_after")
    assert (before == after, int(before) > 0) == (True, True)
    attempt_keys = (
        "model_calls",
        "tokens",
        "seconds",
        "cost_usd_micros",
        "gh_requests",
        "tool_calls",
        "tool_errors",
        "tool_error_top",
        "tool_error_class",
    )
    for line in lines:
        for key in attempt_keys:
            assert key in line
            line.pop(key)
        for optional_key in ("models", "input_tokens_p50", "input_tokens_max", "model", "route"):
            line.pop(optional_key, None)
    assert lines == [
        {
            "job": "refine",
            "repo": REPO,
            "item": f"#{number}",
            "result": result,
            "success": success,
            "class": failure,
            "infra": infra,
            "first_pass": first_pass,
            "attempt": "1",
            "tries": "1",
            "branch_runs": "1",
            "pipeline": "1",
            "unit": "-",
            **extra,
        }
        for number, result, success, failure, infra, first_pass, extra in (
            (
                first,
                "ready",
                "true",
                "none",
                "false",
                "true",
                {},
            ),
            (second, "error", "false", "provider", "true", "false", {}),
        )
    ]


@pytest.mark.parametrize(
    ("refused", "klass"),
    [
        (AICredentialsError("The provider rejected the key."), "provider"),
        (AIKeySpendLimitError("The key reached its spend limit."), "spend_limit"),
    ],
    ids=["refused-key", "spend-limit"],
)
def test_a_round_that_a_refused_key_ends_logs_the_error_line_of_its_item(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
    refused: AICredentialsError,
    klass: str,
) -> None:
    """A refused key ends the round at the first model call of its first item. The round logs
    the `error` line of that item with the class of the error, so the result lines show the
    outage, writes only the job record of the item, because a refused key says nothing about its
    text, and raises the error as before (#8184, #12463)."""
    first, _second = seed_new_items(store, ("P1-High", "P2-Medium"))
    model_fake.route_error(lambda prompt: True, refused)
    before = len(store.writes)

    with caplog.at_level(logging.INFO), pytest.raises(type(refused)) as raised:
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    assert raised.value is refused
    assert {key: line[key] for key in ("job", "item", "result", "success", "class", "infra")} == {
        "job": "refine",
        "item": f"#{first}",
        "result": "error",
        "success": "false",
        "class": klass,
        "infra": "true",
    }
    assert (set(store.writes[before:]), store.comments_on(first)) == ({"set_marks"}, [])


def test_a_write_that_fails_logs_the_error_and_the_class_of_the_write(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A write that fails logs `error` with the class of the failure, not the next step of the
    item that the round planned (#4845)."""
    number = seed_item(store, "New", "P1-High")
    store.fail_write(write="set_marks", item=number)
    model_fake.answer(READY)

    with caplog.at_level(logging.INFO), pytest.raises(RoadmapRefineError) as raised:
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    assert list(raised.value.failed_items) == [number]
    assert (line["result"], line["success"], line["class"]) == ("error", "false", "ci_infra")


def test_a_ready_proposal_that_waits_on_the_alternatives_verdict_logs_a_success(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A public item with no verdict of the alternatives row waits on that verdict, with no model
    call (#9646, #2951). The wait is the intended result of refine, so the line is a success (#6037)."""
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    assert [
        (line["item"], line["result"], line["success"], line["first_pass"])
        for line in result_fields(caplog)
    ] == [(f"#{number}", "alternatives", "true", "true")]


@pytest.mark.parametrize(
    ("findings", "verdict", "step", "success"),
    [([], "approved", "ready", "true"), ([FALSE_PREMISE], "refused", "retry", "false")],
)
def test_each_review_of_an_item_of_a_bot_logs_its_verdict_and_its_open_findings(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
    findings: list[Finding],
    verdict: str,
    step: str,
    success: str,
) -> None:
    number = _seed_of_a_bot(store)
    model_fake.route(_is_review, Verification(findings=findings))
    model_fake.answer(READY)

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = result_fields(caplog)
    assert [(line["job"], line["result"], line.get("findings")) for line in lines] == [
        ("refine_judge", verdict, str(len(findings))),
        ("refine", step, None),
    ]
    assert [line["success"] for line in lines] == [success, success]
    assert {line["item"] for line in lines} == {f"#{number}"}
    assert len(lines[0]["body_hash"]) == 64


def test_refine_judge_result_line_records_proposal_body_hash(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`log_judge_result` records `body_hash` equal to the SHA-256 of the proposal body (#5905)."""
    from hashlib import sha256

    from devops_cli.roadmap.refine.refine_judge import log_judge_result
    from devops_cli.roadmap.stores.store import JudgeVerdict

    proposal_body = "## Problem statement\nFix the retry loop.\n"

    with caplog.at_level(logging.INFO):
        log_judge_result(
            "acme/widgets",
            5905,
            JudgeVerdict.APPROVED,
            round_num=1,
            findings=0,
            proposal_body=proposal_body,
        )

    lines = [
        line
        for line in result_fields(caplog)
        if line["job"] == "refine_judge" and line["item"] == "#5905"
    ]
    assert len(lines) == 1
    assert lines[0]["body_hash"] == sha256(proposal_body.strip().encode("utf-8")).hexdigest()


def test_refine_result_line_contains_model_call_tokens(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One `refine` attempt records the fake model call tokens on its result line (#6360)."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    model_fake.answer(
        ModelAnswer(content=READY.model_dump_json(), input_tokens=100, output_tokens=23)
    )

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine"]
    assert len(lines) == 1
    assert lines[0].get("tokens") == "123"


def test_refine_judge_result_line_contains_model_call_tokens(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One `refine_judge` attempt records the fake model call tokens on its result line (#6360)."""
    _seed_of_a_bot(store)
    model_fake.route(
        _is_review,
        ModelAnswer(
            content=Verification(findings=[]).model_dump_json(), input_tokens=100, output_tokens=23
        ),
    )
    model_fake.answer(READY)

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert len(lines) == 1
    assert lines[0].get("tokens") == "123"


def test_refine_and_refine_judge_keep_separate_token_counts(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`refine` does not count nested `refine_judge` tokens in its own `tokens=` field (#6360)."""
    _seed_of_a_bot(store)
    model_fake.route(
        _is_review,
        ModelAnswer(
            content=Verification(findings=[]).model_dump_json(), input_tokens=20, output_tokens=3
        ),
    )
    model_fake.answer(
        ModelAnswer(content=READY.model_dump_json(), input_tokens=80, output_tokens=20)
    )

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    by_job = {line["job"]: line for line in result_fields(caplog)}
    assert by_job["refine"].get("tokens") == "100"
    assert by_job["refine_judge"].get("tokens") == "23"


def test_cannot_build_round_result_line_names_cannot_build_and_not_form_check(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A refine round ending in cannot-build logs `result=cannot_build` and no `form_check`
    failure (#7266)."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    model_fake.answer(
        json.dumps(
            {
                "cannot_build": {
                    "reason": "The target moved to another repository.",
                    "evidence": "Removed in commit abc1234.",
                }
            }
        )
    )

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    assert (line["result"], line["success"], line["class"], line.get("failed_1")) == (
        "cannot_build",
        "true",
        "none",
        None,
    )


def test_failed_acceptance_criteria_form_check_records_stop_reason_and_criterion_count(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed `acceptance_criteria` form check records `stop_reason` and the count of
    acceptance criteria on the result line (#7266)."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    model_fake.answer(READY.model_copy(update={"acceptance_criteria": []}))

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    assert (
        line["result"],
        line["class"],
        line["failed_1"],
        line.get("stop_reason"),
        line.get("acceptance_criteria"),
    ) == ("retry", "form_check", "acceptance_criteria", "none", "0")


def test_failed_acceptance_criteria_with_stopped_investigation_records_stop_reason(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed `acceptance_criteria` form check after a stopped investigation names the
    investigation stop reason and criterion count on the result line (#7266)."""
    store.seed_visibility(is_private=True)
    seed_item(store, "New", "P1-High")
    open_fact = QuestionAnswer(question="Where is the helper?", answer="?", kind="fact")
    empty_with_fact = READY.model_copy(
        update={"acceptance_criteria": [], "key_questions": [open_fact]}
    )
    model_fake.answer(empty_with_fact)
    model_fake.route(
        lambda prompt: "open_questions" in prompt,
        UnexpectedModelBehavior("Exceeded maximum output retries (2)"),
    )

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [row for row in result_fields(caplog) if row["job"] == "refine"]
    (line,) = lines
    assert (
        line["result"],
        line["class"],
        line["failed_1"],
        line.get("stop_reason"),
        line.get("acceptance_criteria"),
    ) == ("retry", "form_check", "acceptance_criteria", "output_retries_exhausted", "0")


def test_refine_judge_refusal_records_first_finding_rule(
    store: InMemoryRoadmapStore,
    git_repo: Path,
    model_fake: ModelFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A `refine_judge` refusal names the leading rule of its first open finding (#9899)."""
    _seed_of_a_bot(store)
    second = Finding(
        type=DefectType.IGNORES_EXISTING_CODE,
        severity=Severity.MAJOR,
        where=Locator(part=PlanPart.PROPOSAL, section="problem_statement"),
        problem="Another open finding follows the first.",
        quote=READY.problem_statement,
    )
    model_fake.route(_is_review, Verification(findings=[FALSE_PREMISE, second]))
    model_fake.answer(READY)

    with caplog.at_level(logging.INFO):
        run_refine_adapter(store=store, repo=REPO, clone_path=git_repo)

    lines = [line for line in result_fields(caplog) if line["job"] == "refine_judge"]
    assert len(lines) == 1
    assert (lines[0]["result"], lines[0].get("finding")) == ("refused", "false_premise")


def test_refine_judge_approval_omits_finding_rule(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`log_judge_result` omits `finding` on an approved verdict (#9899)."""
    from devops_cli.roadmap.refine.refine_judge import log_judge_result
    from devops_cli.roadmap.stores.store import JudgeVerdict

    with caplog.at_level(logging.INFO):
        log_judge_result(
            "acme/widgets",
            9899,
            JudgeVerdict.APPROVED,
            round_num=1,
            findings=0,
            proposal_body="## Problem statement\nClean.\n",
        )

    lines = [
        line
        for line in result_fields(caplog)
        if line["job"] == "refine_judge" and line["item"] == "#9899"
    ]
    assert len(lines) == 1
    assert "finding" not in lines[0]
