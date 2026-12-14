"""Tests for implement row queue reporting and backlog cadence switching (#9204)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from devops_cli.roadmap.implement.implement_submit import SubmitResult
from devops_cli.roadmap.run import (
    NO_MODEL_ROWS,
    _run_implement_adapter,
    build_stub_table,
    run_due_jobs,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_run import NOW, POLL_KEY, REPO

pytestmark = pytest.mark.usefixtures("keyring_store")


def test_implement_row_uses_cadence_and_reports_created_plus_waiting(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`_run_implement_adapter` returns `len(created) + int(waiting)` and `implement` uses cadence."""
    row = next(r for r in NO_MODEL_ROWS if r.name == "implement")
    assert row.cadence is not None
    assert row.interval is None

    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_implement_round",
        lambda *_a, **_kw: SubmitResult(created=(), waiting=False),
    )
    idle_outcome = _run_implement_adapter(seeded_store, repo=REPO, clone_path=tmp_path)
    assert idle_outcome.queue == 0

    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_implement_round",
        lambda *_a, **_kw: SubmitResult(created=(), waiting=True),
    )
    waiting_outcome = _run_implement_adapter(seeded_store, repo=REPO, clone_path=tmp_path)
    assert waiting_outcome.queue == 1

    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_implement_round",
        lambda *_a, **_kw: SubmitResult(created=("devops-cli-implement-1",), waiting=False),
    )
    created_outcome = _run_implement_adapter(seeded_store, repo=REPO, clone_path=tmp_path)
    assert created_outcome.queue == 1


def test_implement_row_cadence_switches_between_slow_and_backlog_intervals(
    seeded_store: InMemoryRoadmapStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A round with queue 0 uses `interval_minutes` (30m); queue 1 uses `backlog_interval_minutes` (7m)."""
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_INTERVAL_MINUTES", "30")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_BACKLOG_INTERVAL_MINUTES", "7")
    monkeypatch.setenv("DEVOPS_CLI_ROADMAP_IMPLEMENT_BACKLOG_THRESHOLD", "1")

    state = {"result": SubmitResult(created=(), waiting=False)}
    monkeypatch.setattr(
        "devops_cli.roadmap.run.run_implement_round",
        lambda *_a, **_kw: state["result"],
    )

    # First round with no work -> queue=0 -> slow interval (30m).
    table = build_stub_table(
        {
            "implement": lambda store, **_: _run_implement_adapter(
                store, repo=REPO, clone_path=tmp_path
            )
        }
    )
    run_due_jobs(REPO, seeded_store, {POLL_KEY: 1}, table=table, data_dir=tmp_path, now=NOW)
    # After 7m it is NOT due; after 30m it IS due.
    not_due = run_due_jobs(
        REPO,
        seeded_store,
        {POLL_KEY: 1},
        table=table,
        data_dir=tmp_path,
        dry_run=True,
        now=NOW + timedelta(minutes=7),
    )
    assert "implement" not in not_due
    due_slow = run_due_jobs(
        REPO,
        seeded_store,
        {POLL_KEY: 1},
        table=table,
        data_dir=tmp_path,
        dry_run=True,
        now=NOW + timedelta(minutes=30),
    )
    assert "implement" in due_slow

    # Second round with a running Job (`waiting=True`) -> queue=1 -> fast interval (7m).
    state["result"] = SubmitResult(created=(), waiting=True)
    second_at = NOW + timedelta(minutes=30)
    run_due_jobs(REPO, seeded_store, {POLL_KEY: 1}, table=table, data_dir=tmp_path, now=second_at)
    not_due_fast = run_due_jobs(
        REPO,
        seeded_store,
        {POLL_KEY: 1},
        table=table,
        data_dir=tmp_path,
        dry_run=True,
        now=second_at + timedelta(minutes=6),
    )
    assert "implement" not in not_due_fast
    due_fast = run_due_jobs(
        REPO,
        seeded_store,
        {POLL_KEY: 1},
        table=table,
        data_dir=tmp_path,
        dry_run=True,
        now=second_at + timedelta(minutes=7),
    )
    assert "implement" in due_fast
