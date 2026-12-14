"""Which items a refine round takes: by milestone, by priority, by change of body and by the limit
of the round (#1335).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tests.support.fakes.model import ModelFake
import httpx2
import pytest

from devops_cli.config import constants
from devops_cli.config.constants import (
    CONST_ROADMAP_CRITICAL_PRIORITY,
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_START_MARKER,
    CONST_ROADMAP_STATUS_READY,
)
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.body_hash import body_hashes, extract_section_and_outside, hash_text
from devops_cli.roadmap.owner_question import frame_hash
from devops_cli.roadmap.refine.refine import (
    NextStep,
    RefinementProposal,
    apply_refine,
    plan_refine,
    refine_left_out,
    select_candidates,
)
from devops_cli.roadmap.stores.store import (
    ItemField,
    OwnerQuestionRecordKey,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    CRITERION,
    CRITERION_JSON,
    FIRST,
    NO_OPEN_TOOL,
    PLACED,
    REPO,
    SECOND,
    THIRD,
    ApprovingVerifier,
    BodyReadCountingStore,
    MockLLMClient,
    comment_bodies,
    proposal_calls,
    record_alternatives_check,
    refine_round,
    require_item,
    seed_item,
    seed_new_items,
)

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_selection_second_milestone_backlog_priorities_and_cap(store: InMemoryRoadmapStore) -> None:
    # The second open milestone
    n1 = store.seed_issue("Next critical", milestone=SECOND, fields=PLACED)
    n2 = store.seed_issue("Next low", milestone=SECOND, fields=PLACED)
    store.set_field(require_item(store, n1), ItemField.STATUS, "New")
    store.set_field(require_item(store, n1), ItemField.PRIORITY, CONST_ROADMAP_CRITICAL_PRIORITY)
    store.set_field(require_item(store, n2), ItemField.STATUS, "New")
    store.set_field(require_item(store, n2), ItemField.PRIORITY, "P3-Low")

    # Backlog items
    b1 = store.seed_issue("Backlog critical", fields=PLACED)
    b2 = store.seed_issue("Backlog ready", fields=PLACED)
    b3 = store.seed_issue("Backlog blocked", fields=PLACED)
    store.set_field(require_item(store, b1), ItemField.STATUS, "New")
    store.set_field(require_item(store, b1), ItemField.PRIORITY, CONST_ROADMAP_CRITICAL_PRIORITY)
    store.set_field(require_item(store, b2), ItemField.STATUS, CONST_ROADMAP_STATUS_READY)
    store.set_field(require_item(store, b3), ItemField.STATUS, "Blocked")

    selected, _skipped = select_candidates(store, limit=3)
    sel_nums = [it.number for it in selected]
    assert (
        sel_nums,
        b2 not in sel_nums,
        b3 not in sel_nums,
    ) == ([n1, b1, n2], True, True)


def test_a_new_backlog_critical_item_comes_before_a_milestone_item_of_lower_priority(
    store: InMemoryRoadmapStore,
) -> None:
    """Every critical item comes first in a round, in a milestone or not (#9817)."""
    milestone_low = store.seed_issue("Milestone low", milestone=FIRST, fields=PLACED)
    backlog_critical = store.seed_issue("Backlog critical", fields=PLACED)
    store.set_field(require_item(store, milestone_low), ItemField.STATUS, "New")
    store.set_field(require_item(store, milestone_low), ItemField.PRIORITY, "P3-Low")
    store.set_field(require_item(store, backlog_critical), ItemField.STATUS, "New")
    store.set_field(
        require_item(store, backlog_critical), ItemField.PRIORITY, CONST_ROADMAP_CRITICAL_PRIORITY
    )

    selected, _waiting = select_candidates(store, limit=1)

    assert [it.number for it in selected] == [backlog_critical]


def test_an_unchanged_item_that_waits_on_a_body_edit_is_selected_once_its_body_changes(
    store: InMemoryRoadmapStore,
) -> None:
    """An item refine could not write a design for waits on a body edit alone: selection leaves
    it out, with that next step, until a person edits the body (#1758)."""
    num = store.seed_issue("Item", body="Initial content", fields=PLACED)
    item = require_item(store, num)
    store.set_field(item, ItemField.STATUS, "New")
    outside, _ = extract_section_and_outside("Initial content")
    store.set_marks(
        item,
        {
            RefineRecordKey.BODY_HASH: hash_text(outside),
            RefineRecordKey.SECTION_HASH: None,
            RefineRecordKey.NEXT_STEP: "edit",
        },
    )

    selected_unchanged, waiting = select_candidates(store)
    store.as_actor("alice").write_issue_body(num, "Updated content by human")
    selected_changed, _ = select_candidates(store)
    assert (
        selected_unchanged,
        [(w.item.number, w.step, w.details) for w in waiting],
        [it.number for it in selected_changed],
    ) == ([], [(num, "edit", ())], [num])


def test_a_later_milestone_is_refined_once_the_second_one_is_ready(
    store: InMemoryRoadmapStore,
) -> None:
    """With the second open milestone all Ready, refine takes the third one's New items,
    highest priority first, up to its limit (#1515)."""
    store.seed_milestone(THIRD, due_on=date(2026, 11, 12))
    seed_item(store, CONST_ROADMAP_STATUS_READY, "P1-High", milestone=SECOND, refined=True)
    later = [
        seed_item(store, "New", priority, milestone=THIRD)
        for priority in ("P1-High", "P2-Medium", "P1-High", "P1-High")
    ]
    selected, _skipped = select_candidates(store, limit=3)
    assert [it.number for it in selected] == [later[0], later[2], later[3]]


def test_a_critical_fix_in_the_first_milestone_goes_before_any_later_item(
    store: InMemoryRoadmapStore,
) -> None:
    """A New critical fix in the first open milestone is taken before a later milestone's item,
    even one of the same priority (#1515)."""
    planned = seed_item(store, "New", CONST_ROADMAP_CRITICAL_PRIORITY, milestone=SECOND)
    fix = seed_item(
        store, "New", CONST_ROADMAP_CRITICAL_PRIORITY, milestone=FIRST, labels=("type/bug",)
    )
    selected, _skipped = select_candidates(store)
    assert [it.number for it in selected] == [fix, planned]


def test_ready_items_refine_never_saw_are_taken_in_each_milestone_and_backlog_p0_p1(
    store: InMemoryRoadmapStore,
) -> None:
    """A Ready item refine holds no record of is taken like a New one in each open milestone and
    among the backlog's P0/P1 items; one refine already saw and a lower-priority backlog one are
    not (#1515)."""
    ready = CONST_ROADMAP_STATUS_READY
    first = seed_item(store, ready, CONST_ROADMAP_CRITICAL_PRIORITY, milestone=FIRST)
    seed_item(store, ready, "P1-High", milestone=SECOND, refined=True)
    planned = seed_item(store, ready, "P2-Medium", milestone=SECOND)
    backlog = seed_item(store, ready, "P1-High")
    seed_item(store, ready, "P3-Low")
    selected, _skipped = select_candidates(store, limit=10)
    assert [it.number for it in selected] == [first, planned, backlog]


def test_a_ready_item_refine_finds_not_ready_goes_back_to_new_and_then_waits_on_a_person(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """Refine sets a Ready item it never saw back to New when its proposal is not ready, and the
    one owner question asks a person about the suspected block, which the frame names in the
    section. The labels hold the Status, so the frame holds no Status sentence (#6196). The next
    round leaves the item waiting on that person (#1515, #1758, #3077)."""
    store.seed_visibility(is_private=True)
    number = seed_item(store, CONST_ROADMAP_STATUS_READY, "P1-High", milestone=SECOND)
    blocked = RefinementProposal(
        existing_tool=NO_OPEN_TOOL,
        problem_statement="Needs the owner's decision.",
        acceptance_criteria=[CRITERION],
        suspected_block="Waiting on the owner",
    )
    llm = MockLLMClient(proposal=blocked)
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo, model=llm))
    again = plan_refine(store, repo=REPO, source=git_repo, model=llm)
    (comment,) = comment_bodies(store, number)
    record = require_item(store, number).job_record
    assert (
        require_item(store, number).status,
        comment.startswith(constants.CONST_ROADMAP_REFINE_COMMENT_MARKER),
        "Status" in comment,
        "Suspected block" in comment,
        comment.count("Waiting on the owner"),
        frame_hash(comment),
        record.get(OwnerQuestionRecordKey.HASH),
        record.get(OwnerQuestionRecordKey.TEXT),
        again.refined_items,
        [(w.item.number, w.step) for w in again.waiting_items],
    ) == (
        "New",
        True,
        False,
        True,
        0,
        record.get(OwnerQuestionRecordKey.HASH),
        frame_hash(comment),
        "Waiting on the owner",
        [],
        [(number, "person")],
    )


def _changed_section_item(store: InMemoryRoadmapStore) -> int:
    """A New backlog P1 whose refine section hashes as its record, which a person then edits."""
    body = (
        f"Body\n\n{CONST_ROADMAP_REFINE_START_MARKER}\n## Proposed design\nOld.\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}"
    )
    number = seed_item(store, "New", "P1-High", body=body)
    store.set_marks(
        require_item(store, number),
        {
            RefineRecordKey.BODY_HASH: body_hashes(body)[0],
            RefineRecordKey.SECTION_HASH: body_hashes(body)[1],
        },
    )
    store.as_actor("alice").write_issue_body(number, body.replace("Old.", "New."))
    return number


def test_a_changed_section_takes_a_round_and_records_its_hash(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """A section that does not hash as `refine.section_hash` is input for the next round: the round
    reads it, plans the item again, writes a new section and records its hash (#8478)."""
    store.seed_visibility(is_private=True)
    number = _changed_section_item(store)
    model_fake.answer(_SPLIT_PROPOSAL)

    refine_round(store, git_repo)

    body = store.read_issue_body(number)
    _, section = extract_section_and_outside(body)
    assert (
        model_fake.call_count,
        section is not None and "New." not in section,
        require_item(store, number).job_record.get(RefineRecordKey.SECTION_HASH),
    ) == (1, True, body_hashes(body)[1])


def test_a_changed_section_under_item_takes_a_round(
    git_repo: Path, store: InMemoryRoadmapStore
) -> None:
    """`--item` refines an item whose section does not hash as the record: it makes one model call
    and plans a new section, in place of the edit step that it took before (#8478)."""
    number = _changed_section_item(store)
    record_alternatives_check(store, number, "none")
    llm = MockLLMClient()

    plan = plan_refine(
        store,
        repo=REPO,
        source=git_repo,
        item_number=number,
        model=llm,
        verifier=ApprovingVerifier(),
    )
    refined = plan.refined_items[0]
    _, section = extract_section_and_outside(refined.new_body)

    assert (len(llm.calls), refined.skip_reason, section is not None and "New." not in section) == (
        1,
        None,
        True,
    )


# ── The hourly round: no Ready count stops it, and no model call when nothing changed ──

# A proposal refine leaves New: it does not fit one pull request.
_SPLIT_PROPOSAL = json.dumps(
    {
        "existing_tool": NO_OPEN_TOOL,
        "problem_statement": "Two changes in one item.",
        "acceptance_criteria": [CRITERION_JSON],
        "fits_one_pr": False,
        "split_offs": ["The first change.", "The second change."],
    }
)


def test_a_backlog_full_of_ready_items_stops_refine_from_no_new_item_up_to_the_limit(
    git_repo: Path, store: InMemoryRoadmapStore, model_fake: ModelFake
) -> None:
    """Twelve Ready items in the backlog do not stop a round. It asks the model about the New
    item of an open milestone first, then about the backlog's New items by priority, and stops
    at `--limit` alone. The board shows the Ready count to the person who plans (#2004)."""
    store.seed_visibility(is_private=True)
    for _ in range(12):
        seed_item(store, CONST_ROADMAP_STATUS_READY, "P2-Medium", refined=True)
    planned = seed_item(store, "New", "P3-Low", milestone=FIRST)
    backlog = [
        seed_item(store, "New", priority)
        for priority in ("P3-Low", "P2-Medium", "P1-High", "P3-Low")
    ]
    model_fake.answer(_SPLIT_PROPOSAL)

    plan_refine(store, repo=REPO, source=git_repo, limit=4)

    assert [json.loads(call.prompt)["number"] for call in model_fake.calls] == [
        planned,
        backlog[2],
        backlog[1],
        backlog[0],
    ]


def test_the_planned_limit_does_not_stop_a_round_from_setting_a_new_item_ready(
    git_repo: Path,
    store: InMemoryRoadmapStore,
    model_fake: ModelFake,
    config: Callable[..., Path],
) -> None:
    """The Planned limit is a rule of the stage job alone: with it at 1 and 50 Planned items, a
    refine round still takes the one New item of the backlog and sets it Ready with one model
    call, as it does with no Planned items (#3633)."""
    config(roadmap={"stage": {"planned_limit": 1}})
    store.seed_visibility(is_private=True)
    for _ in range(50):
        seed_item(store, "Planned", "P2-Medium")
    number = seed_item(store, "New", "P3-Low")
    model_fake.answer(
        json.dumps(
            {
                "existing_tool": NO_OPEN_TOOL,
                "problem_statement": "The item needs a design.",
                "acceptance_criteria": [CRITERION_JSON],
            }
        )
    )

    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo, limit=1))

    assert (
        len(proposal_calls(model_fake)),
        [json.loads(call.prompt)["number"] for call in proposal_calls(model_fake)],
        require_item(store, number).status,
    ) == (1, [number], CONST_ROADMAP_STATUS_READY)


def test_a_round_after_refine_left_items_new_leaves_them_waiting_reading_no_body_or_model(
    git_repo: Path,
    store: BodyReadCountingStore,
    scripted_gateway: Callable[..., list[httpx2.Request]],
) -> None:
    """Items a real round refined and left New with a split proposed still wait on that split in
    the next round, which reads no issue body, selects nothing and sends the gateway no request,
    with a Ready item that has a recorded section among them (#1515, #1539, #1758)."""
    numbers = seed_new_items(store)
    seed_item(store, CONST_ROADMAP_STATUS_READY, "P2-Medium", milestone=SECOND, refined=True)
    sent = scripted_gateway({}, default=_SPLIT_PROPOSAL)
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))
    first_round = len(sent)
    store.body_reads.clear()
    again = plan_refine(store, repo=REPO, source=git_repo)
    assert (
        first_round,
        len(sent),
        store.body_reads,
        again.refined_items,
        [(w.item.number, w.step) for w in again.waiting_items],
        [require_item(store, number).status for number in numbers],
    ) == (3, 3, [], [], [(number, "split") for number in numbers], ["New"] * 3)


def test_editing_one_settled_items_body_selects_only_it_with_one_body_read_and_one_model_call(
    git_repo: Path,
    store: BodyReadCountingStore,
    scripted_gateway: Callable[..., list[httpx2.Request]],
) -> None:
    """A person's edit outside the refine section unsettles that item alone; the planning round
    that follows reads its body once, sends one request, and writes nothing (#1539)."""
    first, second, third = seed_new_items(store)
    sent = scripted_gateway({}, default=_SPLIT_PROPOSAL)
    apply_refine(store, plan_refine(store, repo=REPO, source=git_repo))
    store.as_actor("alice").write_issue_body(
        second, store.read_issue_body(second) + "\n\nAnd one more requirement."
    )
    store.body_reads.clear()
    writes_before, requests_before = store.job_writes(), len(sent)

    again = plan_refine(store, repo=REPO, source=git_repo)

    assert (
        [refined.item.number for refined in again.refined_items],
        [(w.item.number, w.step) for w in again.waiting_items],
        store.body_reads,
        len(sent) - requests_before,
        store.job_writes() == writes_before,
    ) == ([second], [(first, "split"), (third, "split")], [second], 1, True)


def test_select_candidates_leaves_out_human_and_agent_claims_and_keeps_service(
    store: InMemoryRoadmapStore,
) -> None:
    """`select_candidates`, `--item`, and `refine_left_out` leave out items claimed by a person or
    an agent, while `owner/service` remains selectable (#8961)."""
    human = seed_item(store, "New", "P1-High", labels=("owner/human",))
    agent = seed_item(store, "New", "P1-High", labels=("owner/agent",))
    service = seed_item(store, "New", "P2-Medium", labels=("owner/service",))

    selected, waiting = select_candidates(store)
    waiting_map = {w.item.number: (w.step, w.details) for w in waiting}

    assert [it.number for it in selected] == [service]
    assert waiting_map[human] == (
        NextStep.NONE,
        (MESSAGES.roadmap.item_left_claimed.format(owner="human"),),
    )
    assert waiting_map[agent] == (
        NextStep.NONE,
        (MESSAGES.roadmap.item_left_claimed.format(owner="agent"),),
    )

    one_selected, one_waiting = select_candidates(store, item_number=human)
    assert one_selected == []
    assert [(w.item.number, w.step, w.details) for w in one_waiting] == [
        (human, NextStep.NONE, (MESSAGES.roadmap.item_left_claimed.format(owner="human"),))
    ]
    assert refine_left_out(store, require_item(store, human)) == (
        MESSAGES.roadmap.item_left_claimed.format(owner="human")
    )
