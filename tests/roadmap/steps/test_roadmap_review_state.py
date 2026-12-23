"""What a green head needs next, from the record and the labels (`review_next`, #5521)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Final

import pytest

from devops_cli.roadmap.steps.review_state import ReviewNext, ReviewTries, review_next
from devops_cli.roadmap.stores.store import ImplementRecordKey, ReviewRecordKey, StageRecordKey

NOW: Final = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
PULL: Final = 7
HEAD: Final = "a" * 40
OLD: Final = "b" * 40
FIX: Final = ("verdict/fix-implementation",)
CHANGED: Final = ("verdict/issue-changed",)
PASS: Final = ("verdict/mergeable",)

_DELIVERY: Final[dict[Any, str]] = {
    ImplementRecordKey.PR: str(PULL),
    ImplementRecordKey.RESULT: "drafted",
}
_PLAN: Final[dict[Any, str]] = {StageRecordKey.PR: str(PULL)}
_STOPPED: Final[dict[Any, str]] = {ReviewRecordKey.STOPPED: f"{PULL}:{HEAD}"}


def _judged(verdict: str, *, head: str = HEAD, rounds: int = 1) -> dict[Any, str]:
    return {
        ReviewRecordKey.PULL: str(PULL),
        ReviewRecordKey.KEY: f"{PULL}:{head}:abc",
        ReviewRecordKey.VERDICT: verdict,
        ReviewRecordKey.ROUNDS: str(rounds),
    }


def _tries(count: int, answered: int, *, minutes_ago: int, head: str = HEAD) -> dict[Any, str]:
    started = int((NOW - timedelta(minutes=minutes_ago)).timestamp())
    return {ReviewRecordKey.TRIES: ReviewTries(count, answered, started).text(PULL, head)}


def _next(record: dict[Any, str], labels: tuple[str, ...], **facts: bool) -> ReviewNext:
    values = {"draft": True, "repairs": True} | facts
    return review_next(record, labels, PULL, HEAD, now=NOW, **values)


@pytest.mark.parametrize(
    ("record", "labels", "expected"),
    [
        pytest.param({}, (), "review", id="new"),
        pytest.param(_judged("mergeable"), PASS, "ready", id="passed"),
        pytest.param(_judged("needs_fix"), PASS, "ready", id="an-agent-overrules-the-finding"),
        pytest.param(_judged("needs_fix"), FIX, "fix", id="needs-fix"),
        pytest.param(_judged("needs_fix", rounds=3), FIX, "stop", id="no-round-left"),
        pytest.param(_judged("issue_changed"), CHANGED, "stop", id="issue-changed"),
        pytest.param(
            _judged("needs_fix", head=OLD, rounds=3), FIX, "review", id="no-round-left-and-new-head"
        ),
        pytest.param({}, PASS, "review", id="a-label-and-no-record"),
        pytest.param({}, FIX, "review", id="a-fix-label-and-no-record"),
        pytest.param(_judged("needs_fix"), (), "review", id="a-record-and-no-label"),
    ],
)
def test_the_record_and_the_label_together_say_what_a_head_needs(
    record: dict[Any, str], labels: tuple[str, ...], expected: str
) -> None:
    """A head is judged when the record and a label say so. Each other head gets its reviews, also
    after a write that failed between the two, and also when no fix round is left."""
    assert _next(_DELIVERY | record, labels) == expected


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        pytest.param({"repairs": False}, "stop", id="no-unit-repairs-a-draft"),
        pytest.param({"repairs": False, "draft": False}, "wait", id="a-ready-pull-request"),
    ],
)
def test_a_finding_that_no_unit_repairs_stops_only_a_draft(
    facts: dict[str, bool], expected: str
) -> None:
    assert _next(_DELIVERY | _judged("needs_fix"), FIX, **facts) == expected


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        pytest.param(_DELIVERY | {ImplementRecordKey.STOPPED: "x"}, "wait", id="stopped"),
        pytest.param(
            {ImplementRecordKey.PR: str(PULL), ImplementRecordKey.RESULT: "stopped"},
            "wait",
            id="retry-before-the-implement-job",
        ),
        pytest.param(_DELIVERY, "review", id="implement-ran-again-with-no-new-head"),
        pytest.param(_PLAN, "review", id="retry-of-a-plan"),
        pytest.param({}, "wait", id="returned"),
    ],
)
def test_a_head_that_stopped_its_item_does_not_stop_it_again(
    record: dict[Any, str], expected: str
) -> None:
    """A retry and a return of a person stay: the row neither stops the item again for the same
    head nor reviews it, until the implement Job ran again or a plan was retried."""
    assert _next(record | _judged("issue_changed") | _STOPPED, CHANGED) == expected


def test_a_pull_request_that_the_item_gave_up_never_stops_the_item() -> None:
    """After a return, the old draft can get a new head and new reviews, but the item is not its
    item any more."""
    assert _next(_judged("issue_changed"), CHANGED) == "wait"


@pytest.mark.parametrize(
    ("tries", "expected"),
    [
        pytest.param(_tries(1, 0, minutes_ago=5), "wait", id="the-job-runs"),
        pytest.param(_tries(1, 0, minutes_ago=61), "review", id="the-job-ended"),
        pytest.param(_tries(3, 0, minutes_ago=5), "wait", id="the-last-job-runs"),
        pytest.param(_tries(3, 0, minutes_ago=61), "give_up", id="three-jobs-ended"),
        pytest.param(_tries(5, 3, minutes_ago=61), "review", id="tries-after-a-stop"),
        pytest.param(_tries(3, 0, minutes_ago=61, head=OLD), "review", id="another-head"),
        pytest.param({ReviewRecordKey.TRIES: "broken"}, "review", id="unreadable"),
    ],
)
def test_a_review_job_with_no_verdict_is_followed_by_two_others(
    tries: dict[Any, str], expected: str
) -> None:
    """A Job that ends with no verdict gets a next one after its deadline, and the item stops after
    three."""
    assert _next(_DELIVERY | tries, ()) == expected


def test_the_count_of_the_tries_goes_on_after_an_answer() -> None:
    """The count names the Job, so an answer starts a new count of tries and no name comes again."""
    tries = ReviewTries().start(NOW).start(NOW).answer()
    record = {ReviewRecordKey.TRIES: tries.start(NOW).text(PULL, HEAD)}

    held = ReviewTries.read(record, PULL, HEAD)

    assert (held.last, held.answered, held.spent, tries.runs(NOW)) == (3, 2, False, False)
