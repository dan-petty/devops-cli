"""A check that failed by a failure of the infrastructure is tried again soon, and each other failed
check after `roadmap.alternatives.retry_days` (#11686)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES,
    CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR,
)
from devops_cli.roadmap.alternatives import (
    AlternativesWriter,
    Check,
    CheckFailure,
    body_hash_of,
    fast_lane_due,
    select_items,
)
from devops_cli.roadmap.due import DueSubject, Job, due_jobs
from devops_cli.roadmap.failure import FailureClass
from devops_cli.roadmap.job_result import INFRA_CLASSES
from devops_cli.roadmap.stores.store import AlternativesRecordKey, Item, ItemField, Verdict
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/app"
FAILED = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
RETRY_DAYS = 4  # Not the default, so a reader of the default fails.
EARLY = timedelta(hours=1)
LATE = timedelta(days=RETRY_DAYS)
SECOND = timedelta(seconds=1)
KEYS = (
    AlternativesRecordKey.FAILED_CLASS,
    AlternativesRecordKey.INFRA_FAILURES,
    AlternativesRecordKey.INFRA_FAILURES_BODY,
)


@pytest.fixture(autouse=True)
def _web_on(config: Callable[..., Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """A public repository with a search provider, so the fast lane can be on."""
    for name in ("DEVOPS_CLI_FIRECRAWL_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    config(search={"providers": ["firecrawl"]}, firecrawl={"api_key": "fc-test"})


@pytest.fixture(params=["New", "Ready"])
def number(store: InMemoryRoadmapStore, request: pytest.FixtureRequest) -> int:
    """An open item of priority P1 with no check, which `select_items` and the wake take."""
    return store.seed_issue(
        "fix(app): read each file",
        body="The job needs to read every file of a directory.",
        fields={ItemField.PRIORITY: "P1-High", ItemField.STATUS: request.param},
        author_association="COLLABORATOR",
    )


def _item(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _fail(
    store: InMemoryRoadmapStore,
    number: int,
    klass: FailureClass | None = FailureClass.PROVIDER,
    *,
    at: datetime = FAILED,
    error: str = "AIClientError",
) -> None:
    """Record a failed check of item `number`, as a run of the job does."""
    failure = CheckFailure(_item(store, number), "The check failed.", error, at, klass)
    AlternativesWriter(store, REPO).settle(failure)


def _taken(store: InMemoryRoadmapStore, number: int, now: datetime) -> bool:
    """Whether a round takes the item. The round, the wake of an urgent item and the due jobs that
    `devops roadmap explain` prints give one answer."""
    selection = select_items(
        store, item_number=None, limit=5, recheck_days=30, retry_days=RETRY_DAYS, now=now
    )
    taken = [item.number for item in selection.selected] == [number]
    woken = fast_lane_due(
        store, store.open_items(), now=now, last_success=None, retry_days=RETRY_DAYS
    )
    subject = DueSubject(_item(store, number), now=now, alternatives_retry_days=RETRY_DAYS)
    assert (woken, Job.ALTERNATIVES in due_jobs(subject)) == (taken, taken)
    return taken


@pytest.mark.parametrize("klass", sorted(INFRA_CLASSES))
def test_an_infrastructure_failure_is_tried_again_after_the_wait_of_its_class(
    store: InMemoryRoadmapStore, number: int, klass: FailureClass
) -> None:
    """The wait is 1 hour, and 5 minutes for an outage of the network to GitHub (#12219)."""
    wait = timedelta(minutes=5) if klass is FailureClass.NETWORK else EARLY
    _fail(store, number, klass)

    assert not _taken(store, number, FAILED + wait - SECOND)
    assert _taken(store, number, FAILED + wait)


@pytest.mark.parametrize(
    ("klass", "error"),
    [
        (None, CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR),
        (None, "UsageLimitExceeded"),
        (FailureClass.PARSER, "StructuredOutputValidationError"),
    ],
)
def test_each_other_failure_keeps_the_delay_of_the_setting(
    store: InMemoryRoadmapStore, number: int, klass: FailureClass | None, error: str
) -> None:
    _fail(store, number, klass, error=error)

    assert not _taken(store, number, FAILED + LATE - SECOND)
    assert _taken(store, number, FAILED + LATE)


def _fail_each_hour(store: InMemoryRoadmapStore, number: int, times: int) -> datetime:
    """Record `times` failures of the provider, one after each early delay, and give the time of
    the last one."""
    at = FAILED
    for index in range(times):
        at = FAILED + index * EARLY
        _fail(store, number, at=at)
    return at


def test_the_early_tries_of_one_text_are_limited(store: InMemoryRoadmapStore, number: int) -> None:
    last = _fail_each_hour(store, number, CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES)
    assert _taken(store, number, last + EARLY)

    last = last + EARLY
    _fail(store, number, at=last)
    assert not _taken(store, number, last + LATE - SECOND)
    assert _taken(store, number, last + LATE)

    last = last + LATE
    _fail(store, number, at=last)
    assert not _taken(store, number, last + LATE - SECOND)


def test_a_new_text_gets_its_own_early_tries(store: InMemoryRoadmapStore, number: int) -> None:
    last = _fail_each_hour(store, number, CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES + 1)
    store.edit_body_by_hand(number, store.raw_body(number).replace("every file", "one file"))
    assert _taken(store, number, last + EARLY)

    _fail(store, number, at=last + EARLY)
    assert _item(store, number).job_record[AlternativesRecordKey.INFRA_FAILURES] == "1"


def test_a_refused_reply_ends_the_count(store: InMemoryRoadmapStore, number: int) -> None:
    last = _fail_each_hour(store, number, CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES)
    _fail(store, number, None, at=last + EARLY, error=CONST_ROADMAP_ALTERNATIVES_REFUSED_ERROR)

    record = _item(store, number).job_record
    assert [record.get(key) for key in KEYS] == [None, None, None]


def test_a_written_check_clears_the_count(store: InMemoryRoadmapStore, number: int) -> None:
    _fail(store, number)
    item = _item(store, number)
    assert [bool(item.job_record.get(key)) for key in KEYS] == [True, True, True]

    AlternativesWriter(store, REPO).settle(
        Check(
            item=item,
            verdict=Verdict.NONE,
            tool=None,
            covers=(),
            lacks=(),
            searches=(),
            sources=(),
            checked_at=FAILED + EARLY,
            body_hash=body_hash_of(item.body),
            new_body=item.body,
            comment="",
        )
    )

    record = _item(store, number).job_record
    assert [record.get(key) for key in KEYS] == [None, None, None]
