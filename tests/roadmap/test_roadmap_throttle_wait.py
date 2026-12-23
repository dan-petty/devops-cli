"""The stalled check skips an item that waits behind the stage or implement limit (#10771).

An item that the selection leaves out only because higher-priority items fill the stage run limit,
the Planned queue is at `roadmap.stage.planned_limit`, or higher-priority items fill the implement
run limit waits its turn. It is not stuck. An item that a rule leaves out, or whose stage unit
failed, stays stalled.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.github.metrics import get_item_age_metrics, stalled_items
from devops_cli.roadmap.explain import waits_behind_throttle
from devops_cli.roadmap.implement.implement import parse_implement_filters
from devops_cli.roadmap.phase import is_stalled
from devops_cli.roadmap.run import repo_clone_path
from devops_cli.roadmap.stage.stage import parse_filters
from devops_cli.roadmap.stores.store import (
    ItemField,
    StageRecordKey,
    encode_job_record,
    with_record,
)
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import ROADMAP_STALLED_ITEMS
from tests.support.fakes.otlp import FakeCollector
from tests.support.roadmap_implement import BRANCH, TITLE, JobWorld, merge_plan
from tests.support.roadmap_stage import STAGE_REPO, run_git

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

STAGE_FILTERS = ("status=ready",)
IMPLEMENT_FILTERS = ("status=ready", "status=planned")


def _seed(
    world: JobWorld,
    *,
    priority: str = "P2-Medium",
    status: str = "Ready",
    title: str = TITLE,
    labels: tuple[str, ...] = ("type/bug", "effort/low"),
    body: str = "The job drops a label.",
    updated_at: datetime | None = None,
) -> int:
    """An open Item with a priority, a status and an author that the jobs trust."""
    return world.store.seed_issue(
        title,
        body=body,
        labels=labels,
        fields={ItemField.STATUS: status, ItemField.PRIORITY: priority},
        author_association="OWNER",
        updated_at=updated_at,
    )


def _waits(
    world: JobWorld,
    numbers: list[int],
    *,
    stage_limit: int = 3,
    implement_limit: int = 1,
    planned_limit: int = 20,
) -> frozenset[int]:
    """The numbers of `numbers` that wait behind the stage or implement throttle."""
    items = [item for number in numbers if (item := world.store.item(number)) is not None]
    return waits_behind_throttle(
        world.store,
        repo=STAGE_REPO,
        source=world.repo.clone,
        items=items,
        stage_filters=parse_filters(STAGE_FILTERS),
        implement_filters=parse_implement_filters(IMPLEMENT_FILTERS),
        stage_limit=stage_limit,
        implement_limit=implement_limit,
        planned_limit=planned_limit,
        pulls={},
        running_units=(),
        now=datetime.now(UTC),
    )


def test_a_ready_item_behind_the_stage_run_limit_waits_behind_the_throttle(
    job_world: JobWorld,
) -> None:
    now = datetime.now(UTC)
    higher = [
        _seed(
            job_world,
            priority="P0-Critical",
            title=f"fix(roadmap): a higher item {index}",
            updated_at=now,
        )
        for index in range(3)
    ]
    target = _seed(job_world, updated_at=now - timedelta(hours=48))

    throttled = _waits(job_world, [*higher, target])

    assert throttled == frozenset({target})
    item = job_world.store.item(target)
    assert item is not None
    assert is_stalled(item, now=now) is True
    assert is_stalled(item, now=now, waits_for_throttle=True) is False


def test_a_ready_item_behind_the_planned_limit_waits_behind_the_throttle(
    job_world: JobWorld,
) -> None:
    now = datetime.now(UTC)
    for index in range(2):
        _seed(
            job_world,
            status="Planned",
            priority="P1-High",
            title=f"fix(roadmap): a planned item waits {index}",
            updated_at=now,
        )
    target = _seed(job_world, updated_at=now - timedelta(hours=48))

    throttled = _waits(job_world, [target], planned_limit=2)

    assert throttled == frozenset({target})
    item = job_world.store.item(target)
    assert item is not None
    assert is_stalled(item, now=now, waits_for_throttle=True) is False


def test_a_planned_item_behind_the_implement_run_limit_waits_behind_the_throttle(
    job_world: JobWorld,
) -> None:
    now = datetime.now(UTC)
    target = _seed(
        job_world,
        status="Planned",
        priority="P2-Medium",
        title="fix(roadmap): the planned item waits",
        updated_at=now - timedelta(hours=48),
    )
    merge_plan(job_world.repo, number=target)

    throttled = _waits(job_world, [job_world.number, target], implement_limit=1)

    assert throttled == frozenset({target})
    item = job_world.store.item(target)
    assert item is not None
    assert is_stalled(item, now=now) is True
    assert is_stalled(item, now=now, waits_for_throttle=True) is False


def test_a_ready_item_left_out_by_a_stage_rule_is_not_a_throttle_wait(
    job_world: JobWorld,
) -> None:
    now = datetime.now(UTC)
    number = _seed(
        job_world,
        title="wip(roadmap): the job drops a label",
        updated_at=now - timedelta(hours=48),
    )

    throttled = _waits(job_world, [number])

    assert throttled == frozenset()
    item = job_world.store.item(number)
    assert item is not None
    assert is_stalled(item, now=now, waits_for_throttle=number in throttled) is True


def test_a_ready_item_with_a_failed_stage_unit_is_not_a_throttle_wait(
    job_world: JobWorld,
) -> None:
    now = datetime.now(UTC)
    failed_at = now - timedelta(minutes=5)
    body = with_record(
        "The job drops a label.",
        encode_job_record(
            {},
            {
                StageRecordKey.FAILED_AT: failed_at.isoformat(),
                StageRecordKey.FAILED_CLASS: "provider",
            },
        ),
    )
    number = _seed(job_world, body=body, updated_at=now - timedelta(hours=48))

    throttled = _waits(job_world, [number])

    assert throttled == frozenset()
    item = job_world.store.item(number)
    assert item is not None
    assert is_stalled(item, now=now, waits_for_throttle=number in throttled) is True


def test_the_stalled_list_and_the_metric_omit_the_throttled_item(job_world: JobWorld) -> None:
    now = datetime.now(UTC)
    old = now - timedelta(hours=48)
    higher = [
        _seed(
            job_world,
            priority="P0-Critical",
            title=f"fix(roadmap): a higher item {index}",
            updated_at=now,
        )
        for index in range(3)
    ]
    throttled = _seed(job_world, updated_at=old)
    failed = _seed(
        job_world,
        title="wip(roadmap): the job drops a label",
        updated_at=old,
    )

    listed = stalled_items(job_world.store, STAGE_REPO, lambda: now, source=job_world.repo.clone)
    _, _, phases, _ = get_item_age_metrics(
        job_world.store, STAGE_REPO, lambda: now, source=job_world.repo.clone
    )

    assert [entry.item.number for entry in listed] == [failed]
    assert throttled not in [entry.item.number for entry in listed]
    ready = next(metric for metric in phases if metric.phase == "ready")
    assert (ready.count, ready.stalled_count) == (len(higher) + 2, len(listed))


def test_a_planned_item_behind_the_implement_limit_is_omitted_from_the_list_and_metric(
    job_world: JobWorld,
) -> None:
    now = datetime.now(UTC)
    target = _seed(
        job_world,
        status="Planned",
        priority="P2-Medium",
        title="fix(roadmap): the planned item waits",
        updated_at=now - timedelta(hours=48),
    )
    merge_plan(job_world.repo, number=target)

    listed = stalled_items(job_world.store, STAGE_REPO, lambda: now, source=job_world.repo.clone)
    _, _, phases, _ = get_item_age_metrics(
        job_world.store, STAGE_REPO, lambda: now, source=job_world.repo.clone
    )

    assert [entry.item.number for entry in listed] == []
    planned = next(metric for metric in phases if metric.phase == "planned")
    assert planned.stalled_count == len(listed)


def test_the_metrics_job_writes_no_ref_of_the_clone_that_a_sweep_fetches(
    job_world: JobWorld,
    cli: Callable[..., Any],
    config: Callable[..., Any],
    isolate_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    otlp: FakeCollector,
) -> None:
    """A sweep can fetch while the metrics job reads the same clone, and two fetches at one time
    fail on the lock of a ref (#11129). A Staged item is due for implement and a Ready item for
    stage, and `main` and the staged branch moved on `origin` since the sweep. The job reads the
    commits of the last fetch, sends its counts, and leaves each ref of the clone as it was."""
    _seed(job_world, updated_at=datetime.now(UTC) - timedelta(hours=48))
    config(
        service={"repos": [STAGE_REPO], "github_app": {"token_repository": STAGE_REPO}},
        roadmap={"stage": {"filter": list(STAGE_FILTERS)}},
    )
    clone = repo_clone_path(isolate_data_dir, STAGE_REPO)
    clone.parent.mkdir(parents=True)
    shutil.copytree(job_world.repo.clone, clone)
    job_world.repo.push_branch(BRANCH)
    merge_plan(job_world.repo, number=9)
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)
    refs = run_git(clone, "for-each-ref")
    started = len(job_world.programs.calls)

    result = cli("roadmap", "metrics")

    ran = [call.argv for call in job_world.programs.calls[started:] if str(clone) in call.argv]
    assert result.exit_code == 0, result.output
    assert otlp.points(ROADMAP_STALLED_ITEMS.name) != []
    assert any("log" in argv and f"origin/main..origin/{BRANCH}" in argv for argv in ran)
    assert [argv for argv in ran if "fetch" in argv] == []
    assert run_git(clone, "for-each-ref") == refs
