"""The check that an item has an open tool that covers it: the question it asks, the reply that
closes it and the record it keeps (#1335).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import pytest
import time_machine

from devops_cli.config import constants
from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER,
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.exceptions.roadmap import RoadmapItemChangedError
from devops_cli.roadmap.refine.refine import (
    DesignOption,
    QuestionAnswer,
    RefinementProposal,
    apply_refine,
    plan_refine,
)
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    QUESTION,
    READY,
    REPO,
    proposal_calls,
    refine_round,
    replies_sent,
    require_item,
    seed_item,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


# ── The recorded check of the alternatives job (#2652) ────────────────────────

_SCANNER = "https://github.com/example/scanner"


_OTHER_SCANNER = "https://github.com/example/other-scanner"


_LACKS = "No SARIF output."


def _record_check(
    store: InMemoryRoadmapStore,
    number: int,
    verdict: str,
    *,
    tool: str | None = _SCANNER,
    comment: bool = True,
) -> None:
    """What the alternatives job leaves on item `number`: its block in the body, its keys in the
    job record, and its comment, unless `comment` is false (a comment that failed or was deleted)."""
    body = store.read_issue_body(number)
    block = (
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\n"
        f"Alternatives check of 2026-10-29: {verdict}.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    )
    # A new check replaces the block of the last one, where it stands.
    if CONST_ROADMAP_ALTERNATIVES_START_MARKER in body:
        start = body.index(CONST_ROADMAP_ALTERNATIVES_START_MARKER)
        end = body.index(CONST_ROADMAP_ALTERNATIVES_END_MARKER) + len(
            CONST_ROADMAP_ALTERNATIVES_END_MARKER
        )
        store.write_issue_body(number, f"{body[:start]}{block}{body[end:]}")
    else:
        store.write_issue_body(number, f"{body}\n\n{block}")
    store.set_marks(
        require_item(store, number),
        {
            AlternativesRecordKey.CHECKED_AT: datetime.now(UTC).isoformat(),
            AlternativesRecordKey.VERDICT: verdict,
            AlternativesRecordKey.TOOL: tool,
        },
    )
    if comment:
        store.comment(
            number,
            f"{CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER}\n## Alternatives check: {verdict}\n"
            f"\nLacks:\n- {_LACKS}",
        )


def _alternatives_sent(model_fake: ModelFake) -> Any:
    """The `alternatives` key of the last proposal request."""
    return json.loads(proposal_calls(model_fake)[-1].prompt)["alternatives"]


_ADOPT = DesignOption(option="Adopt the tool", reason="It covers the scan.")
_KEEP = DesignOption(option="Keep the item", chosen=True, reason="The tool lacks SARIF output.")


def _adopt_or_keep(question: str) -> QuestionAnswer:
    """A decision, with a source and the 2 options it compared, that answers the body question
    numbered 1."""
    return QuestionAnswer(
        question=question,
        answer="Keep the item: the tool lacks SARIF output.",
        kind="decision",
        sources=["src/sample.py:1"],
        options=[_ADOPT, _KEEP],
        body_question=1,
    )


def _with_questions(*answers: QuestionAnswer) -> RefinementProposal:
    return READY.model_copy(update={"key_questions": list(answers)})


def test_an_item_with_a_block_reads_as_unchanged_after_a_round(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Refine records the hash of the body without the job's block, the hash that the check for
    an unchanged item computes: an item with a block waits on its next step, and the model is
    not called again."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "none", tool=None)
    model_fake.answer(QUESTION)
    refine_round(store, git_repo)
    calls = model_fake.call_count

    again = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        again.refined_items,
        [(w.item.number, w.step.value) for w in again.waiting_items],
        model_fake.call_count - calls,
    ) == ([], [(number, "person")], 0)


def test_a_block_that_the_job_writes_during_a_round_is_kept(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    model_fake.answer(READY)
    plan = plan_refine(store, repo=REPO, source=git_repo)

    _record_check(store, number, "none", tool=None)
    applied = apply_refine(store, plan)

    body = store.read_issue_body(number)
    assert (
        applied.refined_count,
        CONST_ROADMAP_ALTERNATIVES_START_MARKER in body,
        CONST_ROADMAP_REFINE_START_MARKER in body,
    ) == (0, True, False)


@pytest.mark.parametrize("verdict", ["partly", "none", "covers"])
def test_the_request_holds_the_recorded_check_and_the_jobs_comment_is_no_reply(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, verdict: str
) -> None:
    """A check of the older form holds what the tool lacks in its comment, not in its block: the
    request keeps that comment, so refine still reads the lacks (#6195)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, verdict, tool=None if verdict == "none" else _SCANNER)
    model_fake.answer(READY)

    plan_refine(store, repo=REPO, source=git_repo)

    sent = _alternatives_sent(model_fake)
    assert (
        sent["verdict"],
        sent["tool"],
        f"Alternatives check of 2026-10-29: {verdict}." in sent["block"],
        _LACKS in sent["comment"],
        replies_sent(model_fake),
    ) == (verdict, None if verdict == "none" else _SCANNER, True, True, [])


def test_the_request_holds_the_result_of_the_block_and_the_whole_evidence_of_the_comment(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The block holds the result of the check: its reason, covers and lacks. The comment of the
    job is the evidence of its run. The request holds both, and the comment whole, however long it
    is: no cut drops a source (#6195)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "partly", comment=False)
    result = f"Reason: The tool scans a directory.\n\nLacks:\n- {_LACKS}"
    store.write_issue_body(
        number,
        store.read_issue_body(number).replace(
            CONST_ROADMAP_ALTERNATIVES_END_MARKER,
            f"{result}\n{CONST_ROADMAP_ALTERNATIVES_END_MARKER}",
        ),
    )
    sources = "\n".join(
        f"- https://example.com/source-{n}"
        for n in range(constants.CONST_ROADMAP_REFINE_MAX_REPLY_TOKENS)
    )
    evidence = (
        f"{CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER}\nThe result changed.\n\n"
        f"<details><summary>Searches (1)</summary>\n\nSources:\n{sources}\n\n</details>"
    )
    store.comment(number, evidence)
    model_fake.answer(READY)

    plan_refine(store, repo=REPO, source=git_repo)

    sent = _alternatives_sent(model_fake)
    assert (result in sent["block"], sent["comment"] == evidence) == (True, True)


def test_the_request_holds_no_check_for_an_item_without_a_block_or_with_a_deleted_one(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    unchecked = seed_item(store, "New", "P1-High")
    deleted = seed_item(store, "New", "P2-Medium")
    _record_check(store, deleted, "covers")
    store.write_issue_body(deleted, "Body P2-Medium")
    model_fake.answer(READY)

    plan_refine(store, repo=REPO, source=git_repo, item_number=unchecked)
    first = _alternatives_sent(model_fake)
    plan_refine(store, repo=REPO, source=git_repo, item_number=deleted)

    assert (first, _alternatives_sent(model_fake)) == (None, None)


def test_an_agent_decides_a_covers_check_with_no_reply_by_a_review_of_2_options(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The owner decision of 2026-12-03 gives the adopt-or-keep question to an agent: the request
    numbers it with no reply of a person, and a decision that compares 2 options and cites a
    verified source closes it. The item does not wait on a person, and the section shows the
    options that the model compared."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))

    plan = refine_round(store, git_repo)

    sent = json.loads(proposal_calls(model_fake)[-1].prompt)
    refined = plan.refined_items[0]
    body = require_item(store, number).body
    assert (
        [q["number"] for q in sent["body_questions"]],
        _SCANNER in sent["body_questions"][0]["question"],
        (refined.next_step.value, refined.open_questions),
        require_item(store, number).status,
        "Rejected: Adopt the tool" in body,
        "(a person decides)" in body,
    ) == ([1], True, ("ready", []), "Ready", True, False)


@pytest.mark.parametrize(
    "answers",
    [
        pytest.param([], id="no-answer"),
        pytest.param(
            [_adopt_or_keep("Adopt the tool?").model_copy(update={"options": [_KEEP]})],
            id="one-option",
        ),
        pytest.param(
            [
                _adopt_or_keep("Adopt the tool?").model_copy(
                    update={"options": [_ADOPT, _KEEP.model_copy(update={"chosen": False})]}
                )
            ],
            id="no-chosen-option",
        ),
        pytest.param(
            [_adopt_or_keep("Adopt the tool?").model_copy(update={"sources": []})],
            id="no-source",
        ),
        pytest.param(
            [_adopt_or_keep("Adopt the tool?").model_copy(update={"kind": "person"})],
            id="a-person-answer",
        ),
    ],
)
def test_a_covers_answer_without_the_options_review_is_a_job_failure_and_no_person_wait(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, answers: list[Any]
) -> None:
    """The review before the decision needs at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` options,
    1 chosen, and a verified source. Any other answer leaves the question open with no mark of a
    question for a person: the round is a job failure that a later round tries again, up to
    `CONST_ROADMAP_REFINE_MAX_TRIES` tries."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    model_fake.answer(_with_questions(*answers))

    plan = refine_round(store, git_repo)

    refined = plan.refined_items[0]
    covers_open = [q for q in refined.open_questions if _SCANNER.split("//")[1] in q]
    assert (
        refined.next_step.value,
        refined.is_ready,
        len(covers_open),
        any(q.endswith("(a person decides)") for q in covers_open),
        require_item(store, number).status,
    ) == ("retry", False, 1, False, "New")


def test_a_reply_and_an_answer_close_the_covers_question_and_set_the_item_ready(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    model_fake.answer(READY)
    refine_round(store, git_repo)
    store.as_actor("alice").comment(number, "Keep it: the tool has no SARIF output.")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))

    plan = refine_round(store, git_repo)

    sent = json.loads(proposal_calls(model_fake)[-1].prompt)
    assert (
        [q["number"] for q in sent["body_questions"]],
        sent["replies"],
        [(r.next_step.value, r.open_questions) for r in plan.refined_items],
        require_item(store, number).status,
    ) == ([1], ["Keep it: the tool has no SARIF output."], [("ready", [])], "Ready")


@pytest.mark.parametrize(
    "answers",
    [
        pytest.param([], id="no-answer"),
        pytest.param(
            [_adopt_or_keep("Adopt the tool?").model_copy(update={"kind": "person"})],
            id="a-person-answer",
        ),
    ],
)
def test_a_reply_without_an_answer_to_the_covers_question_leaves_it_open_as_a_job_failure(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, answers: list[Any]
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    model_fake.answer(READY)
    refine_round(store, git_repo)
    store.as_actor("alice").comment(number, "Let me think about it.")
    model_fake.answer(_with_questions(*answers))

    plan = refine_round(store, git_repo)

    refined = plan.refined_items[0]
    covers_open = [q for q in refined.open_questions if _SCANNER.split("//")[1] in q]
    assert (refined.next_step.value, len(covers_open), refined.is_ready) == ("retry", 1, False)


def test_a_reply_answers_the_covers_question_when_the_jobs_comment_is_missing(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The job writes its comment last: a failed or deleted comment leaves the record and the
    block, and every comment of a person follows the check."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers", comment=False)
    store.as_actor("alice").comment(number, "Keep it: the tool has no SARIF output.")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))

    plan = refine_round(store, git_repo)

    sent = json.loads(proposal_calls(model_fake)[-1].prompt)
    assert (
        [q["number"] for q in sent["body_questions"]],
        sent["alternatives"]["answers"],
        [(r.next_step.value, r.open_questions) for r in plan.refined_items],
    ) == ([1], ["Keep it: the tool has no SARIF output."], [("ready", [])])


def test_the_model_reads_the_answer_to_the_covers_question_after_refine_commented_again(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Refine comments between the answer and a later round: the answer is no more in `replies`,
    so the request carries it in `alternatives.answers` and the round can close the question. The
    first round decides the covers question and leaves a question of another kind open, so refine
    comments."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    store.as_actor("alice").comment(number, "Keep it: the tool has no SARIF output.")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?"), *QUESTION.key_questions))
    refine_round(store, git_repo)
    store.as_actor("bob").comment(number, "Thanks, I read the plan.")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))

    plan = refine_round(store, git_repo)

    sent = json.loads(proposal_calls(model_fake)[-1].prompt)
    assert (
        sent["replies"],
        sent["alternatives"]["answers"],
        [(r.next_step.value, r.open_questions) for r in plan.refined_items],
    ) == (
        ["Thanks, I read the plan."],
        ["Keep it: the tool has no SARIF output.", "Thanks, I read the plan."],
        [("ready", [])],
    )


@pytest.mark.parametrize(
    "marker",
    [
        constants.CONST_ROADMAP_STAGE_COMMENT_MARKER,
        constants.CONST_ROADMAP_INTAKE_REASON_MARKER,
    ],
)
def test_a_comment_of_another_job_is_no_answer_to_the_covers_question(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, marker: str
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    store.comment(number, f"{marker}\nA job wrote this.")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))

    plan = refine_round(store, git_repo)

    sent = json.loads(proposal_calls(model_fake)[-1].prompt)
    assert (
        sent["replies"],
        sent["alternatives"]["answers"],
        [(r.next_step.value, len(r.open_questions)) for r in plan.refined_items],
    ) == ([], [], [("ready", 0)])


@pytest.mark.parametrize("verdict", ["partly", "none", "rejected", "in-use"])
def test_a_check_that_covers_nothing_whole_adds_no_question_and_leaves_the_ready_check_alone(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake, verdict: str
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, verdict, tool=None if verdict == "none" else _SCANNER)
    model_fake.answer(READY)

    plan = refine_round(store, git_repo)

    assert (
        [(r.next_step.value, r.open_questions) for r in plan.refined_items],
        require_item(store, number).status,
    ) == ([("ready", [])], "Ready")


def _asked(store: InMemoryRoadmapStore, number: int) -> str | None:
    return require_item(store, number).job_record.get(RefineRecordKey.ALTERNATIVES_ASKED)


def test_a_ready_item_that_gets_a_covers_check_is_refined_again_and_the_model_decides(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "Ready", "P1-High", refined=True)
    quiet = plan_refine(store, repo=REPO, source=git_repo)
    _record_check(store, number, "covers")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))

    plan = refine_round(store, git_repo)

    assert (
        quiet.refined_items,
        [(r.item.number, r.next_step.value) for r in plan.refined_items],
        require_item(store, number).status,
        _asked(store, number),
    ) == ([], [(number, "ready")], "Ready", _SCANNER)


def test_a_ready_item_whose_covers_question_the_model_leaves_open_goes_back_to_new(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The round is a job failure, which writes only the record, and the stage job takes no item
    with an open covers question: the Ready item goes back to New, and no person waits on it."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "Ready", "P1-High", refined=True)
    _record_check(store, number, "covers")
    model_fake.answer(_with_questions())

    plan = refine_round(store, git_repo)

    item = require_item(store, number)
    assert (
        [(r.next_step.value, r.is_ready) for r in plan.refined_items],
        item.status,
        item.job_record.get(RefineRecordKey.NEXT_STEP),
        _asked(store, number),
    ) == ([("retry", False)], "New", "retry", None)


def test_a_failed_job_on_an_item_whose_status_a_person_changed_frees_the_item(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The write of the record of a failed job sets the Status too. When the store refuses it for
    the Status of the person, refine checks in with `changed` and keeps no check-out (#11968)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, "Ready", "P1-High", refined=True)
    _record_check(store, number, "covers")
    model_fake.answer(_with_questions())
    plan = plan_refine(store, repo=REPO, source=git_repo)
    person = store.as_actor("octocat")
    person.remove_label(number, "status/ready")
    person.add_label(number, "status/blocked")

    with pytest.raises(RoadmapItemChangedError, match=rf"#{number}\b.*Blocked.*Ready"):
        apply_refine(store, plan)

    item = require_item(store, number)
    assert (
        item.status,
        item.job_record.get("refine.job"),
        json.loads(item.job_record["refine.job_result"])["result"],
        item.job_record["refine.attempts"],
        _asked(store, number),
    ) == ("Blocked", None, "changed", "0", None)


def test_the_same_covering_tool_found_again_asks_nothing_and_a_new_tool_asks_again(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """The model decides the question of each item once. The same tool found again asks nothing
    and calls no model, and a new tool, a day later when the cap on refine's comments allows one,
    asks again."""
    store.seed_visibility(is_private=True)
    with time_machine.travel(datetime(2026, 11, 17, 9, tzinfo=UTC), tick=False) as clock:
        ready = seed_item(store, "Ready", "P1-High", refined=True)
        waiting = seed_item(store, "New", "P1-High")
        _record_check(store, ready, "covers")
        _record_check(store, waiting, "covers")
        model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))
        refine_round(store, git_repo)
        calls = model_fake.call_count

        _record_check(store, ready, "covers")
        _record_check(store, waiting, "covers")
        same = plan_refine(store, repo=REPO, source=git_repo)
        same_calls = model_fake.call_count - calls
        clock.shift(timedelta(days=1, hours=1))
        _record_check(store, waiting, "covers", tool=_OTHER_SCANNER)
        new = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        same.refined_items,
        same_calls,
        [(r.item.number) for r in new.refined_items],
        (_asked(store, ready), _asked(store, waiting)),
    ) == ([], 0, [waiting], (_SCANNER, _SCANNER))


def test_a_check_that_no_longer_covers_clears_the_tool_refine_asked_about(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    store.seed_visibility(is_private=True)
    number = seed_item(store, "New", "P1-High")
    _record_check(store, number, "covers")
    model_fake.answer(_with_questions(_adopt_or_keep("Adopt the tool?")))
    refine_round(store, git_repo)
    asked = _asked(store, number)
    store.as_actor("alice").comment(number, "Checked again, please.")
    _record_check(store, number, "none", tool=None)

    refine_round(store, git_repo)

    assert (asked, _asked(store, number)) == (_SCANNER, None)


def test_covers_question_skips_when_item_names_tool_url_or_block_tool_name() -> None:
    """`covers_question` returns None for a named tool (#4899, #4597) and asks for an unnamed
    covering tool (#6443)."""
    from devops_cli.roadmap.alternatives import Verdict
    from devops_cli.roadmap.refine.refine import RecordedCheck, covers_question

    rumdl_url = "https://github.com/rvben/rumdl"
    inf_url = "https://github.com/grafana/grafana-infinity-datasource"
    q_4899 = covers_question(
        RecordedCheck(Verdict.COVERS, rumdl_url, f"Tool: rvben/rumdl ({rumdl_url}), MIT."),
        (),
        title="Lint markdown",
        body="Pin `rumdl` as a dev dependency.",
    )
    q_4597 = covers_question(
        RecordedCheck(
            Verdict.COVERS,
            inf_url,
            f"Tool: yesoreyeram-infinity-datasource ({inf_url}), Apache-2.0.",
        ),
        (),
        title="Add plugin",
        body="Install `yesoreyeram-infinity-datasource@1.0.0`.",
    )
    q_unnamed = covers_question(
        RecordedCheck(
            Verdict.COVERS, inf_url, f"Tool: grafana/grafana-infinity-datasource ({inf_url})."
        ),
        (),
        title="Add widget",
        body="Render a JSON table in Grafana.",
    )
    assert (q_4899, q_4597, q_unnamed is not None) == (None, None, True)


def _alt_comment(
    before_verdict: str | None,
    before_tool: str | None,
    created_at: datetime,
) -> Any:
    from devops_cli.lang import MESSAGES
    from devops_cli.roadmap.stores.store import IssueComment

    texts = MESSAGES.roadmap
    if before_verdict is None:
        before = texts.alternatives_comment_before_none
    elif before_tool:
        before = texts.alternatives_comment_before_tool.format(
            verdict=before_verdict, tool=before_tool
        )
    else:
        before = texts.alternatives_comment_before_no_tool.format(verdict=before_verdict)
    body = (
        f"{CONST_ROADMAP_ALTERNATIVES_COMMENT_MARKER}\n"
        f"{texts.alternatives_comment_changed.format(before=before)}"
    )
    return IssueComment(
        body=body,
        created_at=created_at,
        author_login="devops-cli-service[bot]",
        author_association="CONTRIBUTOR",
    )


def test_covers_question_keeps_person_reply_across_new_comment_for_same_tool() -> None:
    """Replays #4747: a person's reply stays answered across a newer alternatives comment
    when every later comment and the current `covers` check name the same tool."""
    from devops_cli.roadmap.alternatives import Verdict
    from devops_cli.roadmap.refine.refine import CoversQuestion, RecordedCheck, covers_question
    from devops_cli.roadmap.stores.store import IssueComment

    now = datetime(2026, 11, 29, 17, 20, tzinfo=UTC)
    check = RecordedCheck(Verdict.COVERS, _SCANNER, f"Tool: scanner ({_SCANNER}), MIT.")
    comments = [
        _alt_comment("covers", _SCANNER, now),
        IssueComment(
            body="Adopt the tool: example/scanner.",
            created_at=now + timedelta(days=1),
            author_login="alice",
            author_association="OWNER",
        ),
        _alt_comment("in-use", _SCANNER, now + timedelta(days=2)),
    ]

    result = covers_question(check, comments, actor="devops-cli-service")

    assert result is not None
    assert (result.answered, result.answers) == (True, ("Adopt the tool: example/scanner.",))
    assert "same tool" in (CoversQuestion.__doc__ or "")


@pytest.mark.parametrize(
    ("later_comments", "current_tool"),
    [
        pytest.param(
            [
                _alt_comment("in-use", _OTHER_SCANNER, datetime(2026, 11, 29, 17, 20, tzinfo=UTC)),
            ],
            _SCANNER,
            id="later-comment-other-tool",
        ),
        pytest.param(
            [
                _alt_comment("covers", _SCANNER, datetime(2026, 11, 29, 17, 20, tzinfo=UTC)),
            ],
            _OTHER_SCANNER,
            id="current-check-other-tool",
        ),
        pytest.param(
            [
                _alt_comment(None, None, datetime(2026, 11, 29, 17, 20, tzinfo=UTC)),
            ],
            _SCANNER,
            id="later-comment-no-check",
        ),
        pytest.param(
            [
                _alt_comment("covers", _SCANNER, datetime(2026, 11, 28, 17, 20, tzinfo=UTC)),
                _alt_comment("covers", _OTHER_SCANNER, datetime(2026, 11, 29, 17, 20, tzinfo=UTC)),
            ],
            _SCANNER,
            id="intermediate-switch-to-other-tool",
        ),
    ],
)
def test_covers_question_discards_reply_when_tool_changes(
    later_comments: list[Any], current_tool: str
) -> None:
    """When a later alternatives comment or the current check names another tool (or no prior
    tool), a reply before that check does not answer the question."""
    from devops_cli.roadmap.alternatives import Verdict
    from devops_cli.roadmap.refine.refine import RecordedCheck, covers_question
    from devops_cli.roadmap.stores.store import IssueComment

    reply_at = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
    comments = [
        _alt_comment(None, None, reply_at - timedelta(days=1)),
        IssueComment(
            body="Adopt the tool: example/scanner.",
            created_at=reply_at,
            author_login="alice",
            author_association="OWNER",
        ),
        *later_comments,
    ]
    check = RecordedCheck(Verdict.COVERS, current_tool, f"Tool: scanner ({current_tool}), MIT.")

    result = covers_question(check, comments, actor="devops-cli-service")

    assert result is not None
    assert (result.answered, result.answers) == (False, ())


def test_covers_question_ignores_job_bot_and_actor_comments() -> None:
    """A comment from a registered roadmap job, a `[bot]` login, or `actor` stays no answer."""
    from devops_cli.roadmap.alternatives import Verdict
    from devops_cli.roadmap.refine.refine import RecordedCheck, covers_question
    from devops_cli.roadmap.stores.store import IssueComment

    now = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
    check = RecordedCheck(Verdict.COVERS, _SCANNER, f"Tool: scanner ({_SCANNER}), MIT.")
    comments = [
        _alt_comment("covers", _SCANNER, now),
        IssueComment(
            body=f"{constants.CONST_ROADMAP_STAGE_COMMENT_MARKER}\nStage job note.",
            created_at=now + timedelta(minutes=1),
            author_login="alice",
            author_association="OWNER",
        ),
        IssueComment(
            body="Bot comment.",
            created_at=now + timedelta(minutes=2),
            author_login="dependabot[bot]",
            author_association="CONTRIBUTOR",
        ),
        IssueComment(
            body="Service actor comment.",
            created_at=now + timedelta(minutes=3),
            author_login="devops-cli-service",
            author_association="OWNER",
        ),
        _alt_comment("in-use", _SCANNER, now + timedelta(minutes=4)),
        IssueComment(
            body="Later bot comment.",
            created_at=now + timedelta(minutes=5),
            author_login="github-actions[bot]",
            author_association="OWNER",
        ),
        IssueComment(
            body="Later actor comment.",
            created_at=now + timedelta(minutes=6),
            author_login="devops-cli-service",
            author_association="OWNER",
        ),
    ]

    result = covers_question(check, comments, actor="devops-cli-service")

    assert result is not None
    assert (result.answered, result.answers) == (False, ())
