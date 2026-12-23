"""Table tests for the pure function `due_steps(state)` (#5024).

Covers each verdict for a bot pull request and for a person's pull request.
"""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.github.check_verdict import CheckBucket, PRCheckItem
from devops_cli.roadmap.steps.watch import (
    DueStep,
    PRVerdict,
    WatchState,
    WatchVerdict,
    due_steps,
    fix_checks_check,
    review_due,
    verdict,
)


def _passing_checks() -> list[PRCheckItem]:
    return [
        PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.PASS, state="success"),
        PRCheckItem(name="Lint", bucket=CheckBucket.PASS, state="success"),
    ]


def _failing_checks(name: str = "Tests & Coverage") -> list[PRCheckItem]:
    return [
        PRCheckItem(name=name, bucket=CheckBucket.FAIL, state="failure"),
    ]


def _pending_checks() -> list[PRCheckItem]:
    return [
        PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.PENDING, state="pending"),
    ]


@pytest.mark.parametrize(
    ("is_bot", "is_plan", "expected_steps"),
    [
        (True, False, (DueStep.READY,)),
        (True, True, (DueStep.READY,)),
        (False, False, ()),
        (False, True, ()),
    ],
)
def test_due_steps_ready(is_bot: bool, is_plan: bool, expected_steps: tuple[DueStep, ...]) -> None:
    """A READY verdict gives the ready step for bot PRs and nothing for person PRs."""
    state = WatchState(
        pull=101,
        head_sha="a" * 40,
        checks=_passing_checks(),
        is_bot=is_bot,
        is_plan=is_plan,
    )
    assert verdict(state) == WatchVerdict(verdict=PRVerdict.READY, reason="PR #101 is ready.")
    assert due_steps(state) == expected_steps


@pytest.mark.parametrize(
    (
        "is_bot",
        "draft",
        "delivery",
        "conflict_repairs",
        "conflict_ended",
        "labels",
        "author_association",
        "is_cross_repository",
        "stopped",
        "expected_values",
    ),
    [
        (True, True, True, False, False, (), "", False, False, ["stop"]),
        (True, True, True, True, False, (), "", False, False, ["fix_conflict"]),
        (True, True, True, True, True, (), "", False, False, ["stop"]),
        (True, True, False, False, False, (), "", False, False, ["fix_conflict"]),
        (True, False, False, False, False, (), "", False, False, ["draft"]),
        (True, True, False, False, False, ("owner/person",), "", False, False, ["fix_conflict"]),
        (True, False, False, False, False, ("owner/human",), "", False, False, ["fix_conflict"]),
        (False, False, False, False, False, (), "OWNER", False, False, ["fix_conflict"]),
        (False, False, False, False, False, (), "NONE", False, False, []),
        (False, False, False, False, False, (), "OWNER", True, False, []),
        (True, True, False, False, False, (), "", False, True, []),
    ],
    ids=[
        "delivery-draft-mode-not-on",
        "delivery-draft-mode-on",
        "delivery-draft-ended",
        "bot-draft",
        "bot-ready",
        "claimed-bot-draft",
        "claimed-bot-ready",
        "trusted-person",
        "untrusted-person",
        "fork-pr",
        "stopped-item",
    ],
)
def test_due_steps_conflict(
    is_bot: bool,
    draft: bool,
    delivery: bool,
    conflict_repairs: bool,
    conflict_ended: bool,
    labels: tuple[str, ...],
    author_association: str,
    is_cross_repository: bool,
    stopped: bool,
    expected_values: list[str],
) -> None:
    """A CONFLICT verdict gives nothing for stopped items, forks, or untrusted authors; `draft`
    for an unclaimed ready bot PR (#5505); `fix_conflict` for trusted person PRs, claimed PRs,
    unclaimed bot drafts, and delivery drafts in mode `on` whose unit has not ended; and `stop`
    for a delivery draft that no repair owner takes (#5028, #6559)."""
    state = WatchState(
        pull=102,
        head_sha="b" * 40,
        checks=_passing_checks(),
        draft=draft,
        mergeable=False,
        mergeable_state="dirty",
        is_bot=is_bot,
        author_association=author_association,
        is_cross_repository=is_cross_repository,
        stopped=stopped,
        delivery=delivery,
        conflict_repairs=conflict_repairs,
        conflict_ended=conflict_ended,
        labels=labels,
    )
    assert verdict(state) == WatchVerdict(
        verdict=PRVerdict.CONFLICT,
        reason="PR #102 has merge conflicts with base branch 'main'.",
    )
    assert [step.value for step in due_steps(state)] == expected_values


@pytest.mark.parametrize(
    ("is_bot", "draft", "check_name", "expected_steps"),
    [
        (True, True, "Tests & Coverage", (DueStep.FIX_CHECKS,)),
        (True, True, "Static Analysis", (DueStep.FIX_CHECKS,)),
        (True, True, "ci-infra-check", ()),
        (True, True, "Semantic PR title", ()),
        (True, False, "Tests & Coverage", (DueStep.DRAFT,)),
        (False, False, "Tests & Coverage", ()),
        (False, False, "ci-infra-check", ()),
    ],
)
def test_due_steps_failed(
    is_bot: bool, draft: bool, check_name: str, expected_steps: tuple[DueStep, ...]
) -> None:
    """FAILED verdict gives `draft` for a ready bot PR (#5505), `fix_checks` for a draft bot PR
    whose check failed with test, lint or types (#5027), and nothing for CI_INFRA or person PRs."""
    state = WatchState(
        pull=103,
        head_sha="c" * 40,
        draft=draft,
        checks=_failing_checks(check_name),
        is_bot=is_bot,
    )
    v = verdict(state)
    assert v is not None
    assert v.verdict == PRVerdict.FAILED
    assert due_steps(state) == expected_steps


@pytest.mark.parametrize(
    ("check_name", "repairs", "ended", "expected_steps"),
    [
        ("Tests & Coverage", True, (), (DueStep.FIX_CHECKS,)),
        ("Tests & Coverage", False, (), (DueStep.STOP,)),
        ("Tests & Coverage", True, ("Tests & Coverage",), (DueStep.STOP,)),
        ("Tests & Coverage", True, ("Static Analysis",), (DueStep.FIX_CHECKS,)),
        ("Semantic PR title", True, (), (DueStep.STOP,)),
    ],
    ids=["owner", "mode-not-on", "unit-ended", "other-unit-ended", "ci-infra"],
)
def test_a_failed_check_of_a_delivery_draft_has_a_repair_owner_or_stops_the_item(
    check_name: str, repairs: bool, ended: tuple[str, ...], expected_steps: tuple[DueStep, ...]
) -> None:
    """A delivery draft has a repair owner only when mode `on` lets a unit repair, the class of
    the check is one of FIX_CHECK_CLASSES, and the unit of the head and the check has not ended
    with no repair. In each other case the item stops (#6559)."""
    state = WatchState(
        pull=108,
        head_sha="a" * 40,
        checks=_failing_checks(check_name),
        is_bot=True,
        delivery=True,
        repairs=repairs,
        ended_checks=frozenset(ended),
    )
    assert due_steps(state) == expected_steps


def test_the_draft_of_a_stopped_item_gets_no_fix_unit() -> None:
    """A stopped item belongs to a person until `implement: retry`, so the draft that its record
    names as `implement.pr` gets no fix-checks unit, as the ready path leaves it (#6559)."""
    state = WatchState(
        pull=109,
        head_sha="9" * 40,
        checks=_failing_checks("Tests & Coverage"),
        is_bot=True,
        repairs=True,
        stopped=True,
    )
    assert due_steps(state) == ()


@pytest.mark.parametrize("draft", [True, False], ids=["draft", "ready"])
@pytest.mark.parametrize(
    ("claimed", "labels", "expected_draft", "expected_ready"),
    [
        (False, (), (DueStep.FIX_CHECKS,), (DueStep.DRAFT,)),
        (True, (), (), ()),
        (False, ("owner/agent",), (), ()),
        (False, ("owner/service",), (DueStep.FIX_CHECKS,), (DueStep.DRAFT,)),
    ],
    ids=["no-claim", "claimed-item", "claimed-pull", "claim-of-the-service"],
)
def test_a_failed_check_of_a_claimed_bot_pull_request_gets_no_fix_unit(
    claimed: bool,
    labels: tuple[str, ...],
    expected_draft: tuple[DueStep, ...],
    expected_ready: tuple[DueStep, ...],
    draft: bool,
) -> None:
    """A bot pull request with a failed test check gets `fix_checks` (draft) or `draft` (ready,
    #5505) only while no agent and no person claims its item or the pull request (#8177)."""
    expected_steps = expected_draft if draft else expected_ready
    state = WatchState(
        pull=110,
        head_sha="d" * 40,
        draft=draft,
        checks=_failing_checks("Tests & Coverage"),
        is_bot=True,
        claimed=claimed,
        labels=labels,
    )
    v = verdict(state)
    assert v is not None
    assert v.verdict == PRVerdict.FAILED
    assert due_steps(state) == expected_steps


@pytest.mark.parametrize(
    ("delivery", "expected_steps"),
    [(True, (DueStep.STOP,)), (False, ())],
    ids=["delivery-draft", "bot"],
)
def test_due_steps_a_cancelled_check_of_a_delivery_draft_stops_the_item(
    delivery: bool, expected_steps: tuple[DueStep, ...]
) -> None:
    """A cancelled check gets no fix-checks unit, so the item of a delivery draft stops (#6559)."""
    state = WatchState(
        pull=106,
        head_sha="f" * 40,
        checks=[PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.CANCEL, state="cancelled")],
        is_bot=True,
        delivery=delivery,
        repairs=True,
    )
    assert due_steps(state) == expected_steps


def test_due_steps_a_check_that_cannot_be_read_stops_nothing() -> None:
    """A check with no readable conclusion may read next round, so it stops no item."""
    state = WatchState(
        pull=107,
        head_sha="0" * 40,
        checks=[PRCheckItem(name="Semantic PR title", bucket=CheckBucket.UNREAD)],
        is_bot=True,
    )
    assert due_steps(state) == ()


@pytest.mark.parametrize("is_bot", [True, False])
def test_due_steps_pending(is_bot: bool) -> None:
    """PENDING verdict yields no due steps for bot or person PRs."""
    state = WatchState(
        pull=104,
        head_sha="d" * 40,
        checks=_pending_checks(),
        is_bot=is_bot,
    )
    assert due_steps(state) == ()


@pytest.mark.parametrize("is_bot", [True, False])
def test_due_steps_behind(is_bot: bool) -> None:
    """BEHIND verdict yields no due steps for bot or person PRs."""
    state = WatchState(
        pull=105,
        head_sha="e" * 40,
        mergeable=True,
        mergeable_state="behind",
        checks=_passing_checks(),
        is_bot=is_bot,
    )
    assert due_steps(state) == ()


@pytest.mark.parametrize("is_bot", [True, False])
def test_due_steps_threads(is_bot: bool) -> None:
    """THREADS verdict yields no due steps."""
    state = WatchState(
        pull=106,
        head_sha="f" * 40,
        checks=_passing_checks(),
        unresolved_threads=2,
        is_bot=is_bot,
    )
    assert due_steps(state) == ()


@pytest.mark.parametrize("is_bot", [True, False])
def test_due_steps_head_moved(is_bot: bool) -> None:
    """HEAD_MOVED verdict yields no due steps."""
    state = WatchState(
        pull=107,
        head_sha="1" * 40,
        expected_head="2" * 40,
        checks=_passing_checks(),
        is_bot=is_bot,
    )
    assert due_steps(state) == ()


@pytest.mark.parametrize(
    ("is_bot", "is_plan", "expected_steps"),
    [
        (True, False, (DueStep.STATUS_SYNC,)),
        (True, True, (DueStep.STATUS_SYNC, DueStep.CLEANUP)),
        (False, False, (DueStep.STATUS_SYNC,)),
        (False, True, (DueStep.STATUS_SYNC,)),
    ],
)
def test_due_steps_merged_or_closed(
    is_bot: bool, is_plan: bool, expected_steps: tuple[DueStep, ...]
) -> None:
    """MERGED or CLOSED gives status_sync (and cleanup for bot plan PRs)."""
    merged_state = WatchState(
        pull=108,
        head_sha="3" * 40,
        merged=True,
        is_bot=is_bot,
        is_plan=is_plan,
    )
    assert due_steps(merged_state) == expected_steps

    closed_state = WatchState(
        pull=109,
        head_sha="4" * 40,
        state="closed",
        is_bot=is_bot,
        is_plan=is_plan,
    )
    assert due_steps(closed_state) == expected_steps


def test_due_steps_skip_ci() -> None:
    """Commit message with [skip ci] produces no verdict and no due steps."""
    state = WatchState(
        pull=110,
        head_sha="5" * 40,
        commit_message="docs: update readme [skip ci]",
        is_bot=True,
    )
    assert verdict(state) is None
    assert due_steps(state) == ()


def test_due_steps_skips_live_unit() -> None:
    """A pull request whose item has a live unit is skipped."""
    state = WatchState(
        pull=111,
        head_sha="6" * 40,
        checks=_passing_checks(),
        is_bot=True,
        has_live_unit=True,
    )
    assert due_steps(state) == ()


def test_the_fix_unit_takes_the_failed_shard_and_no_cancelled_check() -> None:
    """The check of the unit is the failed check whose log holds the cause: a shard of
    `Tests & Coverage` before the join check, and never a cancelled check (#5027). A cancelled
    check of a delivery draft stops its item instead (#6559)."""
    shard = "Tests & Coverage (shard 2)"
    failed = WatchState(
        pull=104,
        head_sha="d" * 40,
        checks=[
            PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
            PRCheckItem(name=shard, bucket=CheckBucket.FAIL, state="failure"),
        ],
        is_bot=True,
    )
    cancelled = WatchState(
        pull=105,
        head_sha="e" * 40,
        checks=[PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.CANCEL, state="cancelled")],
        is_bot=True,
        delivery=True,
    )

    assert (fix_checks_check(failed), fix_checks_check(cancelled), due_steps(cancelled)) == (
        shard,
        None,
        (DueStep.STOP,),
    )


def test_the_fix_unit_takes_a_failed_fail_to_pass_check() -> None:
    """`Fail-to-Pass Check` has class `test`, so `fix_checks_check` selects it for repair (#8958)."""
    state = WatchState(
        pull=106,
        head_sha="f" * 40,
        checks=[PRCheckItem(name="Fail-to-Pass Check", bucket=CheckBucket.FAIL, state="failure")],
        is_bot=True,
        draft=True,
    )

    assert (fix_checks_check(state), due_steps(state)) == (
        "Fail-to-Pass Check",
        (DueStep.FIX_CHECKS,),
    )


@pytest.mark.parametrize(
    ("labels", "expected_steps"),
    [
        ((), (DueStep.READY,)),
        (("verdict/mergeable",), (DueStep.READY,)),
        (("type/feature", "verdict/issue-changed"), ()),
        (("verdict/fix-implementation",), ()),
    ],
)
def test_a_verdict_label_that_sends_the_work_back_holds_the_ready_step(
    labels: tuple[str, ...], expected_steps: tuple[DueStep, ...]
) -> None:
    """The watch row does not mark ready a green bot pull request that a verdict sent back (#6024)."""
    state = WatchState(
        pull=101,
        head_sha="a" * 40,
        checks=_passing_checks(),
        is_bot=True,
        is_plan=True,
        labels=labels,
    )

    assert due_steps(state) == expected_steps


@pytest.mark.parametrize(
    ("draft", "labels", "review_head", "held", "expected_review"),
    [
        (False, (), "", {}, True),
        (True, (), "", {}, True),
        (False, ("verdict/mergeable",), "", {}, False),
        (True, (), "a" * 40, {}, False),
        (True, ("verdict/fix-implementation",), "", {}, False),
        (True, ("verdict/fix-implementation",), "b" * 40, {}, True),
        (False, ("verdict/mergeable",), "b" * 40, {}, True),
        (True, (), "b" * 40, {"review_rounds_spent": True}, False),
        (True, (), "", {"claimed": True}, False),
        (True, (), "", {"stopped": True}, False),
    ],
    ids=[
        "ready",
        "draft",
        "label-of-another-writer",
        "head-already-judged",
        "needs-fix-of-another-writer",
        "new-head-after-a-fix",
        "new-head-after-a-pass",
        "no-round-left",
        "claimed",
        "stopped",
    ],
)
def test_review_due_takes_each_new_green_head(
    draft: bool,
    labels: tuple[str, ...],
    review_head: str,
    held: dict[str, bool],
    expected_review: bool,
) -> None:
    """A green bot pull request, a draft too, gets its reviews once for each head, while it has a
    round left and no person or agent holds it (#6011, #5521)."""
    state = WatchState(
        pull=101,
        head_sha="a" * 40,
        checks=_passing_checks(),
        is_bot=True,
        draft=draft,
        labels=labels,
        review_head=review_head,
        **held,
    )

    assert review_due(state) is expected_review


_JUDGED: dict[str, Any] = {"review_head": "a" * 40}
_NEEDS_FIX: dict[str, Any] = {
    **_JUDGED,
    "review_fix": True,
    "labels": ("verdict/fix-implementation",),
}


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({}, ()),
        ({"review_passed": True}, (DueStep.READY,)),
        (_NEEDS_FIX, (DueStep.FIX_CHECKS,)),
        ({**_JUDGED, "labels": ("verdict/issue-changed",)}, (DueStep.STOP,)),
        ({**_JUDGED, "labels": ("verdict/discard-implementation",)}, (DueStep.STOP,)),
        ({"review_head": "b" * 40, "labels": ("verdict/issue-changed",)}, ()),
        ({**_NEEDS_FIX, "review_fix_ended": True}, (DueStep.STOP,)),
        ({**_NEEDS_FIX, "review_rounds_spent": True}, (DueStep.STOP,)),
        ({**_NEEDS_FIX, "repairs": False}, (DueStep.STOP,)),
        ({**_NEEDS_FIX, "review_rounds_spent": True, "draft": False}, ()),
        ({**_NEEDS_FIX, "stopped": True}, ()),
        ({"review_gate": False}, (DueStep.READY,)),
    ],
    ids=[
        "not-reviewed",
        "passed",
        "needs-fix",
        "issue-changed",
        "discard",
        "verdict-of-an-earlier-head",
        "fix-changed-nothing",
        "no-round-left",
        "no-repairs",
        "ready-with-no-round-left",
        "stopped",
        "no-gate",
    ],
)
def test_the_gate_of_the_reviews_decides_the_step_of_a_green_head(
    facts: dict[str, Any], expected: tuple[DueStep, ...]
) -> None:
    """With the gate, a green head is ready only after its reviews pass, a head that needs a fix
    gets a fix unit, and a draft that no unit repairs stops (#5521)."""
    state = WatchState(
        **{
            "pull": 101,
            "head_sha": "a" * 40,
            "checks": _passing_checks(),
            "is_bot": True,
            "draft": True,
            "repairs": True,
            "review_gate": True,
            **facts,
        }
    )

    assert due_steps(state) == expected
