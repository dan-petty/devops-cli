"""The urgent wakes of the rows `alternatives` and `refine` (#11199).

A round gives `urgent_placed` to `alternatives` when an open P0 or P1 item that the check can take
became eligible after the last success of the row. It gives `urgent_checked` to `refine` when the
check of an open P0 or P1 item was written after the read time of refine on the item and after the
last success of the row. The cases build on the store, not on a unit result.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_URGENT_CHECKED_KEY,
    CONST_ROADMAP_URGENT_PLACED_KEY,
)
from devops_cli.roadmap.checkout import CheckoutResult
from devops_cli.roadmap.intake.intake_model import ModelPriorityFact, ModelProposal
from devops_cli.roadmap.run import (
    DEFAULT_DUE_TABLE,
    JobOutcome,
    build_stub_table,
)
from devops_cli.roadmap.stores.store import (
    AlternativesRecordKey,
    ItemField,
    RefineRecordKey,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import (
    NOW,
    PLANNED,
    REPO,
    REPO_DIR,
    Clock,
    IntakeModel,
    poll_round,
    run_intake_adapter,
    stamp_successes,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

_ROWS = tuple(row.name for row in DEFAULT_DUE_TABLE)
T = NOW
_KEY_PLACED = CONST_ROADMAP_URGENT_PLACED_KEY
_KEY_CHECKED = CONST_ROADMAP_URGENT_CHECKED_KEY


@pytest.fixture(autouse=True)
def _web_on(config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A public repository with a search provider, so the fast lane can be on."""
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})


def _proposal(priority: str) -> ModelProposal:
    facts: list[ModelPriorityFact] = []
    if priority == "P0-Critical":
        facts = [ModelPriorityFact(criterion="ci_fails", quote="candidate")]
    elif priority == "P1-High":
        facts = [ModelPriorityFact(criterion="retries", quote="candidate")]
    return ModelProposal(
        type="type/feature",
        type_reason="feature.",
        priority_facts=facts,
        priority=priority,
        priority_reason="reason.",
        value="High",
        value_reason="high.",
        effort="Low",
        effort_reason="low.",
    )


def _roadmap(clock: Clock, tmp_path: Path) -> InMemoryRoadmapStore:
    store = InMemoryRoadmapStore(clock=clock)
    store.seed_file(".github/labels.yml", Path(".github/labels.yml").read_text(encoding="utf-8"))
    store.seed_milestone(PLANNED)
    return store


def _place(
    store: InMemoryRoadmapStore,
    clock: Clock,
    tmp_path: Path,
    *,
    at: datetime,
    priority: str = "P1-High",
    title: str = "candidate",
) -> int:
    """Place a new item through the intake unit at the store clock time `at`."""
    clock.now = at
    store.seed_issue(title)
    number = len(store._roadmap.issues)
    repo_dir = tmp_path / REPO_DIR
    repo_dir.mkdir(parents=True, exist_ok=True)
    run_intake_adapter(
        store=store,
        repo=REPO,
        repo_dir=repo_dir,
        now=at,
        model=IntakeModel(proposals={title: _proposal(priority)}),
    )
    item = store.item(number)
    assert item is not None
    assert item.priority == priority
    return number


def _seed(store: InMemoryRoadmapStore, clock: Clock, *, at: datetime, title: str) -> int:
    """Seed an open P1 item with Status New by hand, with no label change event."""
    clock.now = at
    return store.seed_issue(title, fields={ItemField.PRIORITY: "P1-High", ItemField.STATUS: "New"})


def _mark(store: InMemoryRoadmapStore, number: int, **values: str) -> None:
    item = store.item(number)
    assert item is not None
    store.set_marks(item, values)


def _check_result(at: datetime, result: str = "none") -> str:
    return CheckoutResult(job="devops-cli-alternatives-roadmap-1", result=result, time=at).record


def _stamp_all(
    tmp_path: Path,
    at: datetime,
    *,
    omit: tuple[str, ...] = (),
    **overrides: datetime,
) -> None:
    stamps = {name: at for name in _ROWS if name not in omit}
    stamps.update(overrides)
    stamp_successes(tmp_path, **stamps)


def _round(
    store: InMemoryRoadmapStore,
    tmp_path: Path,
    *,
    now: datetime,
    at: datetime | None = None,
    omit: tuple[str, ...] = (),
    **overrides: datetime,
) -> tuple[dict[tuple[str, str, str], int], dict[tuple[str, str, str], int]]:
    """Run one round with every row fresh, and return the batch of `alternatives` and `refine`."""
    _stamp_all(tmp_path, at if at is not None else now, omit=omit, **overrides)
    received: dict[str, dict[tuple[str, str, str], int]] = {
        "alternatives": {},
        "refine": {},
    }

    def capture(name: str) -> Callable[..., JobOutcome]:
        def run(**kwargs: object) -> JobOutcome:
            received[name] = dict(kwargs.get("batch") or {})  # type: ignore[arg-type]
            return JobOutcome()

        return run

    table = build_stub_table({"alternatives": capture("alternatives"), "refine": capture("refine")})
    poll_round(store, tmp_path, now=now, table=table)
    return received["alternatives"], received["refine"]


# ── The cases of `alternatives` ──────────────────────────────────────────────


def test_a_p1_placement_wakes_alternatives_at_ten_minutes(tmp_path: Path) -> None:
    """A P1 placement gives the key at T plus 10 minutes and not at T plus 5 minutes."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    _place(store, clock, tmp_path, at=T)

    early_alternatives, early_refine = _round(store, tmp_path, now=T + timedelta(minutes=5), at=T)
    late_alternatives, late_refine = _round(store, tmp_path, now=T + timedelta(minutes=10), at=T)

    assert (
        _KEY_PLACED in early_alternatives,
        _KEY_PLACED in late_alternatives,
        _KEY_CHECKED in early_refine,
        _KEY_CHECKED in late_refine,
    ) == (False, True, False, False)


def test_a_recent_alternatives_success_suppresses_a_still_unchecked_wake(
    tmp_path: Path,
) -> None:
    """A round at T plus 15 minutes gives no key while the check is still unchecked and the
    last success of `alternatives` is at T plus 10 minutes: the check unit can be in flight."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    _place(store, clock, tmp_path, at=T)

    alternatives, _refine = _round(
        store,
        tmp_path,
        now=T + timedelta(minutes=15),
        at=T + timedelta(minutes=10),
    )

    assert _KEY_PLACED not in alternatives


def test_a_failed_check_waits_for_its_retry_delay(tmp_path: Path) -> None:
    """A failed check gives no key inside its retry delay and gives the key after it."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    _mark(store, number, **{AlternativesRecordKey.FAILED_AT: T.isoformat()})

    inside_alternatives, _ = _round(store, tmp_path, now=T + timedelta(days=2), at=T)
    after_alternatives, _ = _round(store, tmp_path, now=T + timedelta(days=3, minutes=1), at=T)

    assert (_KEY_PLACED in inside_alternatives, _KEY_PLACED in after_alternatives) == (
        False,
        True,
    )


def test_a_p1_label_after_the_retry_delay_wakes_alternatives_at_ten_minutes(
    tmp_path: Path,
) -> None:
    """A P2 item with a failed check whose retry delay ended gets the P1 label after a later
    success of `alternatives`: it gives the key 10 minutes after that label event."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    label_at = T
    number = _place(
        store,
        clock,
        tmp_path,
        at=label_at - timedelta(days=11),
        priority="P2-Medium",
    )
    _mark(
        store,
        number,
        **{AlternativesRecordKey.FAILED_AT: (label_at - timedelta(days=10)).isoformat()},
    )
    clock.now = label_at
    store.as_actor("alice").add_label(number, "priority/p1-high")
    success_at = label_at - timedelta(minutes=5)

    early_alternatives, _ = _round(
        store,
        tmp_path,
        now=label_at + timedelta(minutes=5),
        at=success_at,
    )
    late_alternatives, _ = _round(
        store,
        tmp_path,
        now=label_at + timedelta(minutes=10),
        at=success_at,
    )

    assert (_KEY_PLACED in early_alternatives, _KEY_PLACED in late_alternatives) == (
        False,
        True,
    )


def test_an_item_that_left_the_repository_wakes_no_row(tmp_path: Path) -> None:
    """A P1 item that left the repository gives no key, and the round raises no error."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    store.leave(number)

    alternatives, refine = _round(store, tmp_path, now=T + timedelta(minutes=10), at=T)

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_a_p2_item_wakes_no_row(tmp_path: Path) -> None:
    """A P2 item gives no key to either row."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    _place(store, clock, tmp_path, at=T, priority="P2-Medium")

    alternatives, refine = _round(store, tmp_path, now=T + timedelta(minutes=10), at=T)

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_a_private_repository_wakes_no_row(tmp_path: Path) -> None:
    """A private repository gives no key to either row."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    _place(store, clock, tmp_path, at=T)
    store.seed_visibility(is_private=True)

    alternatives, refine = _round(store, tmp_path, now=T + timedelta(minutes=10), at=T)

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_a_p1_item_in_review_wakes_no_row(tmp_path: Path) -> None:
    """A P1 item that gets the Status In Review gives no key to either row."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    clock.now = T
    item = store.item(number)
    assert item is not None
    store.set_field(item, ItemField.STATUS, "In Review")

    alternatives, refine = _round(store, tmp_path, now=T + timedelta(minutes=10), at=T)

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_an_item_with_no_time_wakes_no_row(tmp_path: Path) -> None:
    """A P1 item with no Priority label event, no failed check and no creation time gives no
    key, also when the row has no last success."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _seed(store, clock, at=T, title="candidate")
    issue = store._roadmap.issues[number]
    store._roadmap.issues[number] = issue.model_copy(update={"created_at": None})

    alternatives, refine = _round(store, tmp_path, now=T, at=T, omit=("alternatives",))

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


# ── The cases of `refine` ────────────────────────────────────────────────────


def test_a_p1_check_wakes_refine_with_no_read_time(tmp_path: Path) -> None:
    """A P1 check written at a time C with no read time makes `refine` due when the last success
    of `refine` is older than C."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    _mark(store, number, **{AlternativesRecordKey.CHECKED_AT: T.isoformat()})

    _alternatives, refine = _round(
        store,
        tmp_path,
        now=T,
        at=T - timedelta(minutes=1),
    )

    assert _KEY_CHECKED in refine


def test_a_check_with_the_same_refine_success_wakes_no_row(tmp_path: Path) -> None:
    """A round at C plus 5 minutes with the last success of `refine` at C gives no key while the
    item has no read time."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    _mark(store, number, **{AlternativesRecordKey.CHECKED_AT: T.isoformat()})

    _alternatives, refine = _round(
        store,
        tmp_path,
        now=T + timedelta(minutes=5),
        at=T,
    )

    assert _KEY_CHECKED not in refine


def test_a_check_written_after_now_wakes_no_row_until_its_time(tmp_path: Path) -> None:
    """An open P1 check written at T plus 5 minutes gives no key to `refine` at T, and gives the
    key at T plus 5 minutes, so a round of refine that writes its read time at T ends the key."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    at = T + timedelta(minutes=5)
    _mark(store, number, **{AlternativesRecordKey.CHECKED_AT: at.isoformat()})

    _alternatives, early_refine = _round(
        store,
        tmp_path,
        now=T,
        at=T - timedelta(minutes=1),
    )
    _alternatives, late_refine = _round(
        store,
        tmp_path,
        now=T + timedelta(minutes=5),
        at=T - timedelta(minutes=1),
    )

    assert (_KEY_CHECKED in early_refine, _KEY_CHECKED in late_refine) == (False, True)


def test_a_check_write_after_its_start_wakes_refine(tmp_path: Path) -> None:
    """A check with `CHECKED_AT` 5 minutes before its `JOB_RESULT` time makes `refine` due when
    the last success of `refine` and the read time are between the two."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    at = T + timedelta(hours=1)
    _mark(
        store,
        number,
        **{
            AlternativesRecordKey.CHECKED_AT: (at - timedelta(minutes=5)).isoformat(),
            AlternativesRecordKey.JOB_RESULT: _check_result(at),
            RefineRecordKey.READ_AT: (at - timedelta(minutes=3)).isoformat(),
        },
    )

    _alternatives, refine = _round(
        store,
        tmp_path,
        now=at,
        at=at - timedelta(minutes=2),
    )

    assert _KEY_CHECKED in refine


def test_a_later_read_time_wakes_no_row(tmp_path: Path) -> None:
    """A check with a read time later than its write gives no key."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    at = T + timedelta(hours=1)
    _mark(
        store,
        number,
        **{
            AlternativesRecordKey.CHECKED_AT: (at - timedelta(minutes=5)).isoformat(),
            AlternativesRecordKey.JOB_RESULT: _check_result(at),
            RefineRecordKey.READ_AT: (at + timedelta(minutes=1)).isoformat(),
        },
    )

    _alternatives, refine = _round(
        store,
        tmp_path,
        now=at + timedelta(minutes=1),
        at=at - timedelta(minutes=1),
    )

    assert _KEY_CHECKED not in refine


# ── The cases of a malformed record ──────────────────────────────────────────


def test_malformed_alternatives_records_wake_no_row(tmp_path: Path) -> None:
    """An item with a malformed `FAILED_AT` and an item with a malformed `CHECKED_AT` give
    `alternatives` no key, and the round raises no error."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    failed = _seed(store, clock, at=T, title="malformed failure")
    checked = _seed(store, clock, at=T, title="malformed check")
    _mark(store, failed, **{AlternativesRecordKey.FAILED_AT: "yesterday"})
    _mark(store, checked, **{AlternativesRecordKey.CHECKED_AT: "yesterday"})

    alternatives, refine = _round(
        store,
        tmp_path,
        now=T,
        at=T - timedelta(minutes=5),
    )

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_malformed_refine_records_wake_no_row(tmp_path: Path) -> None:
    """An item with a malformed `CHECKED_AT` and a valid `JOB_RESULT` of the time T, an item
    with a malformed `JOB_RESULT`, and an item with a malformed `READ_AT` give `refine` no key,
    and the round raises no error."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    bad_check = _seed(store, clock, at=T, title="malformed check time")
    bad_result = _seed(store, clock, at=T, title="malformed result")
    bad_read = _seed(store, clock, at=T, title="malformed read time")
    _mark(
        store,
        bad_check,
        **{
            AlternativesRecordKey.CHECKED_AT: "yesterday",
            AlternativesRecordKey.JOB_RESULT: _check_result(T),
        },
    )
    _mark(
        store,
        bad_result,
        **{
            AlternativesRecordKey.CHECKED_AT: T.isoformat(),
            AlternativesRecordKey.JOB_RESULT: "{not json",
        },
    )
    _mark(
        store,
        bad_read,
        **{
            AlternativesRecordKey.CHECKED_AT: T.isoformat(),
            RefineRecordKey.READ_AT: "yesterday",
        },
    )

    alternatives, refine = _round(
        store,
        tmp_path,
        now=T,
        at=T - timedelta(minutes=5),
    )

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_a_malformed_result_does_not_hide_an_unread_check(tmp_path: Path) -> None:
    """The item with a malformed `JOB_RESULT` next to a P1 item with an unread check makes
    `refine` due."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    bad_result = _seed(store, clock, at=T, title="malformed result")
    unread = _seed(store, clock, at=T, title="unread check")
    _mark(
        store,
        bad_result,
        **{
            AlternativesRecordKey.CHECKED_AT: T.isoformat(),
            AlternativesRecordKey.JOB_RESULT: "{not json",
        },
    )
    _mark(store, unread, **{AlternativesRecordKey.CHECKED_AT: T.isoformat()})

    _alternatives, refine = _round(
        store,
        tmp_path,
        now=T,
        at=T - timedelta(minutes=5),
    )

    assert _KEY_CHECKED in refine


def test_a_failed_at_without_a_time_zone_raises_no_error(tmp_path: Path) -> None:
    """A `FAILED_AT` with no time zone raises no error."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    number = _place(store, clock, tmp_path, at=T)
    _mark(
        store,
        number,
        **{
            AlternativesRecordKey.FAILED_AT: T.replace(tzinfo=None).isoformat(),
        },
    )

    alternatives, refine = _round(
        store,
        tmp_path,
        now=T,
        at=T - timedelta(minutes=5),
    )

    assert (_KEY_PLACED in alternatives, _KEY_CHECKED in refine) == (False, False)


def test_a_placement_writes_the_priority_label_at_the_store_clock(tmp_path: Path) -> None:
    """The placement writes the P1 Priority label at the store clock time T."""
    clock = Clock()
    store = _roadmap(clock, tmp_path)
    at = datetime(2026, 10, 4, 9, 0, tzinfo=UTC)
    number = _place(store, clock, tmp_path, at=at)
    changes = store.label_changes(number)
    assert any(
        change.label is not None and change.label.startswith("priority/") and change.at == at
        for change in changes
    )
