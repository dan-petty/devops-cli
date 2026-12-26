"""Table tests for the pure function `due_steps(state)` (#5024).

Covers each verdict for a bot pull request and for a person's pull request.
"""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.ai.personas import Persona
from devops_cli.github.check_verdict import CheckBucket, CheckVerdictSummary, PRCheckItem
from devops_cli.github.review_records import (
    ReviewRecordsSummary,
    ReviewVerdict,
    read_pr_review_records,
)
from devops_cli.roadmap.steps.review_state import ReviewNext
from devops_cli.roadmap.steps.watch import (
    DueStep,
    PRVerdict,
    WatchState,
    WatchVerdict,
    due_steps,
    fix_checks_check,
    retry_check,
    review_due,
    unrepaired_check,
    verdict,
)
from tests.support.fakes.github import GitHubApiFake, github_json, review_record_comment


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


@pytest.mark.parametrize(
    ("author", "expected_steps"),
    [
        ("Person", ()),
        (None, (DueStep.FIX_CHECKS,)),
    ],
    ids=["person-commit", "app-only"],
)
def test_a_failed_check_on_a_person_branch_gets_no_fix_unit(
    author: str | None, expected_steps: tuple[DueStep, ...]
) -> None:
    """A branch with a commit by a person gets no `fix_checks` step (#11293)."""
    state = WatchState(
        pull=111,
        head_sha="7" * 40,
        checks=_failing_checks("Tests & Coverage"),
        draft=True,
        is_bot=True,
        branch_author=author,
    )
    assert due_steps(state) == expected_steps


@pytest.mark.parametrize(
    ("author", "expected_steps"),
    [
        ("Person", ()),
        (None, (DueStep.FIX_CONFLICT,)),
    ],
    ids=["person-commit", "app-only"],
)
def test_a_conflict_on_a_person_branch_gets_no_fix_unit(
    author: str | None, expected_steps: tuple[DueStep, ...]
) -> None:
    """A trusted same-repo branch with a commit by a person gets no `fix_conflict` step (#11293)."""
    state = WatchState(
        pull=112,
        head_sha="8" * 40,
        mergeable=False,
        mergeable_state="dirty",
        author="alice",
        author_association="MEMBER",
        branch_author=author,
    )
    assert due_steps(state) == expected_steps


@pytest.mark.parametrize(
    ("author", "expected_steps"),
    [
        ("Person", ()),
        (None, (DueStep.FIX_CHECKS,)),
    ],
    ids=["person-commit", "app-only"],
)
def test_a_delivery_draft_on_a_person_branch_gets_no_fix_unit(
    author: str | None, expected_steps: tuple[DueStep, ...]
) -> None:
    """A delivery draft whose failed check a unit would own gets no `fix_checks` step on a branch
    with a commit by a person (#11293)."""
    state = WatchState(
        pull=113,
        head_sha="9" * 40,
        checks=_failing_checks("Tests & Coverage"),
        draft=True,
        is_bot=True,
        delivery=True,
        repairs=True,
        branch_author=author,
    )
    assert due_steps(state) == expected_steps


def test_a_ready_person_branch_and_a_conflicting_non_bot_pull_request_keep_their_steps() -> None:
    """The skip removes only `fix_checks` and `fix_conflict`: a READY state keeps `ready`, and a
    conflicting non-bot trusted pull request gets no `fix_conflict` step (#11293)."""
    ready = WatchState(
        pull=114,
        head_sha="a" * 40,
        checks=_passing_checks(),
        is_bot=True,
        branch_author="Person",
    )
    person_conflict = WatchState(
        pull=115,
        head_sha="b" * 40,
        mergeable=False,
        mergeable_state="dirty",
        is_bot=False,
        author_association="OWNER",
        branch_author="Person",
    )

    assert (due_steps(ready), due_steps(person_conflict)) == ((DueStep.READY,), ())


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


def _delivery_watch_state(checks: Any, **fields: Any) -> WatchState:
    """A delivery draft at `"a" * 40` whose checks are `checks`, with `fields` on top."""
    values: dict[str, Any] = {
        "pull": 120,
        "head_sha": "a" * 40,
        "checks": checks,
        "is_bot": True,
        "draft": True,
        "delivery": True,
    }
    values |= fields
    return WatchState(**values)


@pytest.mark.parametrize(
    ("checks", "fields", "expected"),
    [
        (
            [PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled")],
            {},
            "OpenSpec",
        ),
        (
            [
                PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
                PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled"),
            ],
            {},
            None,
        ),
        (
            [
                PRCheckItem(name="Browser", bucket=CheckBucket.CANCEL, state="cancelled"),
                PRCheckItem(name="Semantic PR title", bucket=CheckBucket.FAIL, state="failure"),
            ],
            {},
            "Browser",
        ),
        (
            [
                PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled"),
                PRCheckItem(name="Browser", bucket=CheckBucket.CANCEL, state="cancelled"),
            ],
            {},
            "OpenSpec",
        ),
        (
            [PRCheckItem(name="K8s / Validate", bucket=CheckBucket.FAIL, state="failure")],
            {},
            "K8s / Validate",
        ),
        (
            [
                PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
                PRCheckItem(name="Browser", bucket=CheckBucket.FAIL, state="failure"),
            ],
            {},
            None,
        ),
        (
            [
                PRCheckItem(name="Browser", bucket=CheckBucket.FAIL, state="failure"),
                PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
            ],
            {},
            None,
        ),
        (
            [
                PRCheckItem(name="CI gate", bucket=CheckBucket.FAIL, state="failure"),
                PRCheckItem(name="K8s / Validate", bucket=CheckBucket.FAIL, state="failure"),
            ],
            {},
            "K8s / Validate",
        ),
        (
            [PRCheckItem(name="CI gate", bucket=CheckBucket.FAIL, state="failure")],
            {},
            "CI gate",
        ),
        (
            [
                PRCheckItem(name="CI gate", bucket=CheckBucket.FAIL, state="failure"),
                PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled"),
            ],
            {},
            "OpenSpec",
        ),
        (
            [
                PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled"),
                PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
            ],
            {},
            None,
        ),
        (
            [PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled")],
            {"draft": False},
            None,
        ),
        (
            [PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled")],
            {"is_cross_repository": True},
            None,
        ),
        (
            [PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled")],
            {"mergeable": False},
            None,
        ),
        (
            CheckVerdictSummary(
                items=[PRCheckItem(name="OpenSpec", bucket=CheckBucket.CANCEL, state="cancelled")],
                unread_reason="GitHub could not read the checks.",
            ),
            {},
            None,
        ),
    ],
    ids=[
        "one-cancelled",
        "failed-fix-check",
        "failed-infra-beside-cancelled",
        "two-cancelled",
        "one-failed-infra",
        "failed-fix-beside-infra",
        "failed-infra-beside-fix",
        "failed-gate-beside-infra",
        "failed-gate-alone",
        "failed-gate-beside-cancelled",
        "cancelled-beside-failed-fix",
        "not-draft",
        "cross-repository",
        "conflict",
        "unread",
    ],
)
def test_retry_check_names_the_check_of_a_delivery_draft_that_gets_the_one_try(
    checks: Any, fields: dict[str, Any], expected: str | None
) -> None:
    """A delivery draft gets one new try for a cancelled check or a failed check of class
    `ci_infra` (#11599, #11652). A failed check of a fix-checks class keeps its path, a join gate
    beside another failed check does not hide the cause, a conflict stays on the conflict path, and
    an unread or non-draft pull request waits."""
    state = _delivery_watch_state(checks, **fields)

    assert retry_check(state) == expected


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
    "checks",
    [
        [
            PRCheckItem(name="Browser", bucket=CheckBucket.FAIL, state="failure"),
            PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
        ],
        [
            PRCheckItem(name="CI gate", bucket=CheckBucket.FAIL, state="failure"),
            PRCheckItem(name="Tests & Coverage", bucket=CheckBucket.FAIL, state="failure"),
        ],
    ],
    ids=["infra-before-fix", "gate-before-fix"],
)
def test_the_fix_unit_takes_a_failed_fix_class_check_beside_another_failed_check(
    checks: list[PRCheckItem],
) -> None:
    """A failed check of `FIX_CHECK_CLASSES` is the check of the fix unit in either order of the
    rollup, also beside a failed check of class `ci_infra` or a failed join gate (#11652)."""
    state = WatchState(
        pull=106,
        head_sha="f" * 40,
        checks=checks,
        is_bot=True,
        draft=True,
    )

    assert (fix_checks_check(state), due_steps(state)) == (
        "Tests & Coverage",
        (DueStep.FIX_CHECKS,),
    )


def test_unrepaired_check_ignores_a_failed_join_gate_beside_the_cause() -> None:
    """A failed join gate before a failed check does not hide the cause of the stop (#11652)."""
    state = WatchState(
        pull=106,
        head_sha="f" * 40,
        checks=[
            PRCheckItem(name="CI gate", bucket=CheckBucket.FAIL, state="failure"),
            PRCheckItem(name="K8s / Validate", bucket=CheckBucket.FAIL, state="failure"),
        ],
        is_bot=True,
        draft=True,
        delivery=True,
    )

    found = verdict(state)
    assert found is not None
    assert (unrepaired_check(state), found.check) == ("K8s / Validate", "K8s / Validate")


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
    ("facts", "expected"),
    [
        ({}, True),
        ({"draft": True}, True),
        ({"labels": ("verdict/mergeable",)}, False),
        ({"review_head": "a" * 40}, False),
        ({"review_head": "b" * 40, "labels": ("verdict/mergeable",)}, True),
        ({"claimed": True}, False),
        ({"stopped": True}, False),
        ({"review": ReviewNext.REVIEW, "labels": ("verdict/mergeable",)}, True),
        ({"review": ReviewNext.WAIT}, False),
        ({"review": ReviewNext.REVIEW, "stopped": True}, False),
        ({"review": ReviewNext.REVIEW, "has_live_unit": True}, False),
    ],
    ids=[
        "ready",
        "draft",
        "label-of-another-writer",
        "head-already-judged",
        "new-head",
        "claimed",
        "stopped",
        "gate-with-a-label-and-no-record",
        "gate-waits",
        "gate-stopped",
        "gate-live-unit",
    ],
)
def test_review_due_takes_each_new_green_head(facts: dict[str, Any], expected: bool) -> None:
    """A green bot pull request, a draft too, gets its reviews while no Job, person or agent holds
    it. Where the reviews gate the ready mark, `review_next` decides (#6011, #5521)."""
    values = {"pull": 101, "head_sha": "a" * 40, "checks": _passing_checks(), "is_bot": True}

    assert review_due(WatchState(**(values | facts))) is expected


@pytest.mark.parametrize(
    ("needs", "stopped", "expected"),
    [
        (None, False, (DueStep.READY,)),
        (ReviewNext.READY, False, (DueStep.READY,)),
        (ReviewNext.FIX, False, (DueStep.FIX_CHECKS,)),
        (ReviewNext.STOP, False, (DueStep.STOP,)),
        (ReviewNext.GIVE_UP, False, (DueStep.STOP,)),
        (ReviewNext.REVIEW, False, ()),
        (ReviewNext.WAIT, False, ()),
        (ReviewNext.FIX, True, ()),
        (ReviewNext.STOP, True, ()),
    ],
)
def test_the_gate_of_the_reviews_decides_the_step_of_a_green_head(
    needs: ReviewNext | None, stopped: bool, expected: tuple[DueStep, ...]
) -> None:
    """Each answer of `review_next` has one step, and a stopped item gets no fix and no second
    stop (#5521)."""
    state = WatchState(
        pull=101,
        head_sha="a" * 40,
        checks=_passing_checks(),
        is_bot=True,
        draft=True,
        stopped=stopped,
        review=needs,
    )

    assert due_steps(state) == expected


def _green_state(head: str, summary: ReviewRecordsSummary) -> WatchState:
    return WatchState(
        pull=101,
        head_sha=head,
        checks=_passing_checks(),
        is_bot=True,
        draft=True,
        labels=("verdict/mergeable",),
        review_records=summary,
    )


def test_a_defects_record_for_the_head_holds_the_ready_step(github_api: GitHubApiFake) -> None:
    """A green bot draft with `verdict/mergeable` and a `defects` record for its head gets no ready
    step (#11455)."""
    head = "a" * 40
    github_api.route(
        "GET",
        "/repos/owner/repo/issues/101/comments?per_page=100",
        github_json(
            [
                review_record_comment(
                    1,
                    head=head,
                    verdict=ReviewVerdict.DEFECTS,
                    lens=Persona.CHALLENGER,
                    author="reviewer-a",
                )
            ]
        ),
    )
    summary = read_pr_review_records("owner/repo", 101, head=head)

    assert DueStep.READY not in due_steps(_green_state(head, summary))


def test_an_empty_summary_keeps_the_ready_step(github_api: GitHubApiFake) -> None:
    """A green bot draft with no review record for its head keeps the ready step (#11455)."""
    head = "a" * 40
    github_api.route("GET", "/repos/owner/repo/issues/101/comments?per_page=100", github_json([]))
    summary = read_pr_review_records("owner/repo", 101, head=head)

    assert due_steps(_green_state(head, summary)) == (DueStep.READY,)
