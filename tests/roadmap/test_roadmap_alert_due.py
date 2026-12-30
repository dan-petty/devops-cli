"""Which alert issue the task job investigates, and how long refine waits for it (#12183)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_ALERT_WAIT_HOURS
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.alert_due import (
    FIRST_EPISODE,
    current_episode,
    due_alerts,
    investigation_of,
    waits_for_investigation,
)
from devops_cli.roadmap.refine.refine import NextStep, plan_refine
from devops_cli.roadmap.run import _run_task_adapter
from devops_cli.roadmap.stores.store import ItemField, TaskRecordKey
from tests.support.alert_issue import BODY, alert_item, fire_again, seed_alert
from tests.support.fakes.roadmap_store import DEFAULT_ROADMAP_MEMORY_REPO, InMemoryRoadmapStore

if TYPE_CHECKING:
    from tests.support.fakes.kubernetes import FakeCluster
    from tests.support.fakes.model import ModelFake

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example-org/example-homelab"
NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def _store(*, is_private: bool = True, at: datetime = NOW) -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO, is_private=is_private, clock=lambda: at)


def _due(store: InMemoryRoadmapStore, runs: int = 10) -> list[int]:
    return [item.number for item in due_alerts(store, max_runs_per_day=runs, now=NOW)]


def test_a_new_alert_issue_is_due_and_no_other_issue_is() -> None:
    store = _store()
    alert = seed_alert(store)
    seed_alert(store, body=f"I saw this text:\n\n{BODY}")
    seed_alert(store, labels=["type/task"])
    seed_alert(store, fields={ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"})
    seed_alert(store, author_association="NONE", author_login="someone")
    seed_alert(store, labels=["type/bug", "owner/human"])

    assert _due(store) == [alert]


def test_no_alert_is_due_in_a_public_repository_or_when_the_visibility_is_not_known() -> None:
    public = _store(is_private=False)
    seed_alert(public)
    unknown = _store()
    seed_alert(unknown)
    unknown.fail_read("repository_is_private", GitHubOperationError("no answer"))

    assert (_due(public), _due(unknown)) == ([], [])


def test_an_alert_is_due_again_only_when_it_starts_again() -> None:
    """The incident step comments the start of the first episode too, and that is no new one."""
    store = _store()
    number = seed_alert(store)
    store.set_marks(alert_item(store, number), {TaskRecordKey.ALERT_EPISODE: FIRST_EPISODE})
    fire_again(store, number, NOW - timedelta(minutes=30))
    assert _due(store) == []

    again = NOW + timedelta(hours=3)
    fire_again(store, number, again)

    assert current_episode(store, alert_item(store, number)) == again.isoformat()
    assert _due(store) == [number]


def test_a_comment_of_an_outside_account_starts_no_episode() -> None:
    store = _store()
    number = seed_alert(store)
    fire_again(store, number, NOW + timedelta(hours=3))
    text = store.comments_on(number)[-1].body
    other = seed_alert(store)
    store.seed_comment(other, text, author_association="NONE", author_login="someone")

    assert current_episode(store, alert_item(store, other)) == FIRST_EPISODE


def test_the_runs_of_a_day_have_a_limit_that_counts_each_issue() -> None:
    store = _store()
    ran = seed_alert(store)
    times = [NOW - timedelta(hours=30), NOW - timedelta(hours=5), NOW - timedelta(hours=1)]
    marks = {
        TaskRecordKey.ALERT_EPISODE: FIRST_EPISODE,
        TaskRecordKey.ALERT_RUNS: " ".join(time.isoformat() for time in times),
    }
    store.set_marks(alert_item(store, ran), marks)
    waiting = seed_alert(store)

    assert (_due(store, runs=2), _due(store, runs=3)) == ([], [waiting])


@pytest.mark.parametrize(
    ("mode", "is_private", "age_hours", "waits"),
    [
        ("on", True, 1, True),
        ("on", True, CONST_ROADMAP_ALERT_WAIT_HOURS, False),
        ("on", False, 1, False),
        ("shadow", True, 1, False),
        ("off", True, 1, False),
    ],
)
def test_refine_waits_for_the_first_result_for_a_limited_time(
    config: Callable[..., Path], mode: str, is_private: bool, age_hours: int, waits: bool
) -> None:
    config(roadmap={"task": {"alerts": {"mode": mode}}})
    store = _store(is_private=is_private, at=NOW - timedelta(hours=age_hours))
    item = alert_item(store, seed_alert(store))

    assert waits_for_investigation(store, item, NOW) is waits
    done = item.model_copy(update={"job_record": {TaskRecordKey.ALERT_EPISODE: FIRST_EPISODE}})
    assert waits_for_investigation(store, done, NOW) is False


def test_a_refine_round_leaves_an_alert_issue_until_its_result(
    config: Callable[..., Path], git_repo: Path, model_fake: ModelFake
) -> None:
    config(roadmap={"task": {"alerts": {"mode": "on"}}})
    repo = DEFAULT_ROADMAP_MEMORY_REPO  # The origin of the checkout of `git_repo`.
    store = InMemoryRoadmapStore(repo=repo, is_private=True)
    number = seed_alert(store)

    plan = plan_refine(store, repo=repo, source=git_repo)

    left = MESSAGES.roadmap.refine_left_alert.format(hours=CONST_ROADMAP_ALERT_WAIT_HOURS)
    assert [(w.item.number, w.step, w.details) for w in plan.waiting_items] == [
        (number, NextStep.NONE, (left,))
    ]
    assert model_fake.call_count == 0


def test_refine_reads_no_investigation_before_the_first_result() -> None:
    store = _store()
    number = seed_alert(store)
    fire_again(store, number, NOW)

    assert investigation_of(store.comments_on(number)) is None


def _workflow_items(cluster: FakeCluster) -> list[str]:
    bodies: list[dict[str, Any]] = [
        call[1]["body"]
        for call in cluster.custom_objects.calls
        if call[0] == "create_namespaced_custom_object" and call[1]["plural"] == "workflows"
    ]
    return [
        parameter["value"]
        for body in bodies
        for parameter in body["spec"]["arguments"]["parameters"]
        if parameter["name"] == "item"
    ]


@pytest.mark.parametrize(("alerts", "first"), [("shadow", "alert"), ("off", "task")])
def test_the_row_submits_an_alert_before_a_task(
    cluster: FakeCluster, config: Callable[..., Path], alerts: str, first: str
) -> None:
    config(roadmap={"task": {"mode": "on", "alerts": {"mode": alerts}}})
    store = InMemoryRoadmapStore(repo=REPO, is_private=True)
    ready = {ItemField.STATUS: "Ready", ItemField.PRIORITY: "P2-Medium"}
    task = store.seed_issue("task: check it", labels=["type/task"], fields=ready)
    alert = seed_alert(store)

    _run_task_adapter(store, repo=REPO)

    assert _workflow_items(cluster) == [str({"alert": alert, "task": task}[first])]


def test_the_row_takes_an_alert_when_the_task_mode_is_off(
    cluster: FakeCluster, config: Callable[..., Path]
) -> None:
    config(roadmap={"task": {"mode": "off", "alerts": {"mode": "on"}}})
    store = InMemoryRoadmapStore(repo=REPO, is_private=True)
    alert = seed_alert(store)

    _run_task_adapter(store, repo=REPO)

    assert _workflow_items(cluster) == [str(alert)]
