"""The check of a P0 or a P1 item makes refine due at once: the alternatives lane wakes the refine
lane with an internal key, because the write of the bot sends no webhook (#9817)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import CONST_ROADMAP_URGENT_CHECKED_KEY
from devops_cli.roadmap.run import JobOutcome, build_stub_table, service_jobs
from devops_cli.server.service import LaneWaker
from tests.support.roadmap_run import (
    POLL,
    REPO,
    labeled_changes,
    serve_over,
    service_github,
)

pytestmark = [
    pytest.mark.usefixtures("keyring_store"),
    pytest.mark.usefixtures("roadmap_bot"),
]

LANE = "alternatives"


class _Enqueues:
    """The enqueue of a manager, which records each call."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []

    def __call__(self, repo: str, source: str, event: str, action: str, *, lane: str) -> bool:
        self.calls.append((repo, (source, event, action), lane))
        return True


def _round(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    outcome: JobOutcome,
    waker: LaneWaker | None,
) -> None:
    serve_over(tmp_path, monkeypatch, service_github(labeled_changes(2, "alice")), stamped=False)
    table = build_stub_table({"alternatives": lambda **_: outcome})
    job: Any = service_jobs(tmp_path, waker=waker)[LANE]
    job(POLL, table=table)


def test_a_check_of_an_urgent_item_wakes_the_refine_lane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    enqueue = _Enqueues()
    waker = LaneWaker()
    waker.bind(enqueue)

    _round(tmp_path, monkeypatch, JobOutcome(checked_urgent=True), waker)

    assert enqueue.calls == [(REPO, CONST_ROADMAP_URGENT_CHECKED_KEY, "refine")]


def test_a_check_of_no_urgent_item_wakes_no_lane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    enqueue = _Enqueues()
    waker = LaneWaker()
    waker.bind(enqueue)

    _round(tmp_path, monkeypatch, JobOutcome(), waker)

    assert enqueue.calls == []


def test_a_round_with_a_waker_that_has_no_manager_ends_with_no_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run with no manager, such as the command line, wakes no lane and fails no round."""
    waker = LaneWaker()

    _round(tmp_path, monkeypatch, JobOutcome(checked_urgent=True), waker)

    assert waker.wake(REPO, CONST_ROADMAP_URGENT_CHECKED_KEY, ["refine"]) is None
