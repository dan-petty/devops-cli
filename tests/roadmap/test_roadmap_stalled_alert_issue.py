"""The issue of the stall alert is no stalled item, so it does not keep its own alert on (#12214)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devops_cli.github.metrics import get_item_age_metrics, stalled_items
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.incident import (
    INCIDENT_BODY_HEADING,
    INCIDENT_SEARCH_MARKER,
    incident_class,
)
from devops_cli.roadmap.phase import is_stalled
from devops_cli.roadmap.stores.store import Item, RefineRecordKey
from tests.support.alert_issue import alert_item, seed_alert
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "example/app"
START = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
LATER = START + timedelta(hours=25)
STALL_ALERT = "warning:RoadmapServiceItemStuck"
OTHER_ALERT = "warning:ArgoWorkflowFailed"


class _Clock:
    def __init__(self, moment: datetime) -> None:
        self.now = moment

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> _Clock:
    return _Clock(START)


@pytest.fixture
def store(clock: _Clock) -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(clock=clock)


def _marker(class_key: str) -> str:
    return f"<!-- {INCIDENT_SEARCH_MARKER}: {class_key} -->\n"


def _alert_body(class_key: str) -> str:
    return f"{INCIDENT_BODY_HEADING}warning_alert)\n\nAn alert is active.\n\n{_marker(class_key)}"


def _seed(store: InMemoryRoadmapStore, body: str) -> Item:
    """An open issue with the text `body` that refine left with a command of an agent."""
    item = alert_item(store, seed_alert(store, body=body))
    store.set_marks(
        item,
        {
            RefineRecordKey.NEXT_STEP: "agent",
            RefineRecordKey.AGENT_COMMAND: "devops roadmap inbox --kind stalled",
            RefineRecordKey.BODY_HASH: body_hashes(item.body)[0],
            RefineRecordKey.COMMENTED_AT: START.isoformat(),
        },
    )
    return alert_item(store, item.number)


@pytest.mark.parametrize(
    ("body", "stalled"),
    [
        pytest.param(_alert_body(STALL_ALERT), False, id="stall-alert"),
        pytest.param(_alert_body(OTHER_ALERT), True, id="other-alert"),
        pytest.param(f"A person quotes it.\n\n{_marker(STALL_ALERT)}", True, id="quoted-class"),
    ],
)
def test_only_the_issue_of_the_stall_alert_is_never_stalled(
    store: InMemoryRoadmapStore, body: str, stalled: bool
) -> None:
    item = _seed(store, body)

    assert is_stalled(item, running_units=set(), now=LATER) is stalled


def test_the_metric_and_the_list_leave_out_the_issue_of_the_stall_alert(
    store: InMemoryRoadmapStore, clock: _Clock
) -> None:
    _seed(store, _alert_body(STALL_ALERT))
    other = _seed(store, _alert_body(OTHER_ALERT))
    clock.now = LATER

    _, _, phases, _ = get_item_age_metrics(store, REPO, clock, running_units=set())
    listed = stalled_items(store, REPO, clock, running_units=set())

    assert sum(phase.stalled_count for phase in phases) == 1
    assert [found.item.number for found in listed] == [other.number]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (_alert_body("warning:TargetDown:ns=logging"), "warning:TargetDown:ns=logging"),
        (f"{INCIDENT_BODY_HEADING}warning_alert)", None),
        (_marker(STALL_ALERT), None),
    ],
    ids=["class", "no-marker", "no-heading"],
)
def test_the_class_comes_from_a_text_of_the_incident_step(body: str, expected: str | None) -> None:
    assert incident_class(body) == expected
