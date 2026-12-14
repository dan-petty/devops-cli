"""The Service's idle repository (#3672) and lane round step timings (#9199)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.roadmap.failure import StepName
from devops_cli.roadmap.run import (
    INTAKE_ROWS,
    JobOutcome,
    repository_is_idle,
    service_job,
)
from devops_cli.roadmap.step_metrics import ROUND_ROW, step_scope
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.listing_snapshot import (
    FileSnapshotStore,
    IncrementalListing,
    reset_held_listings,
)
from devops_cli.roadmap.stores.store import GitHubState, IssueRecord
from devops_cli.server.service import TriggerBatch
from devops_cli.telemetry.exporter import OtlpSignal
from devops_cli.telemetry.instruments import ROADMAP_STEP_SECONDS
from devops_cli.telemetry.tracer import trace_span
from tests.support.fakes.github import RunnerSession
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.otlp import FakeCollector, metric_points
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import seed_item
from tests.support.roadmap_run import POLL_KEY, lane_table

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.usefixtures("keyring_store")

_REPO = "acme/widgets"
_NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _reset_listings() -> Iterator[None]:
    reset_held_listings()
    yield
    reset_held_listings()


def test_a_repository_with_no_open_work_is_idle(store: InMemoryRoadmapStore) -> None:
    assert repository_is_idle(store) is True


def test_a_repository_with_an_open_item_is_busy(store: InMemoryRoadmapStore) -> None:
    seed_item(store, "New", "P1-High")

    assert repository_is_idle(store) is False


def test_intake_lane_round_exports_step_spans_and_histogram_samples(
    tmp_path: Path,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An intake-lane round exports child spans under `service.job` for each outside-row step
    and emits `devops_cli_roadmap_step_seconds` with `row="round"` and `lane="intake"` (#9199)."""
    from devops_cli.roadmap import run as run_mod
    from devops_cli.roadmap.stores import store as roadmap_store

    github = GitHubFake(_REPO)
    github.seed_issue(1, labels=("priority/p2-medium", "status/ready"), body="Open work item.")
    listing = IncrementalListing(FileSnapshotStore(tmp_path / "snapshots"), clock=lambda: _NOW)
    session = RunnerSession(github)
    gh_store = GitHubRoadmapStore(_REPO, runner=github, session=session, listing=listing)
    monkeypatch.setattr(roadmap_store, "get_roadmap_store", lambda _repo, **_: gh_store)
    monkeypatch.setattr(run_mod, "_get_session_login", lambda: "devops-bot")
    monkeypatch.setattr(run_mod, "_resolve_data_dir", lambda _d=None: tmp_path)

    def _intake_runner(**kwargs: Any) -> JobOutcome:
        # Reading items during intake exercises the listing inside a row.
        kwargs["store"].items()
        return JobOutcome()

    table = lane_table(INTAKE_ROWS, intake=_intake_runner)
    # Trigger `newest_issue` via a due_predicate that reads it, plus `comment_stamps` & `idle_check`.
    intake_row = table[0]
    from dataclasses import replace

    due_reading_newest = replace(
        intake_row,
        first_run_due=False,
        due_rule=lambda check: check.newest_issue() is not None or True,
    )
    idle_states: list[tuple[str, bool]] = []
    batch = TriggerBatch(repo=_REPO, counts={POLL_KEY: 1}, first_at=_NOW, last_at=_NOW)

    with trace_span(f"service.job {_REPO}", {"service.repo": _REPO}):
        service_job(
            batch,
            table=(due_reading_newest,),
            lane="intake",
            listing=listing,
            idle=lambda r, is_idle: idle_states.append((r, is_idle)),
        )

    assert idle_states == [(_REPO, False)]

    (round_span,) = [s for s in otlp.spans if s.name == f"service.job {_REPO}"]
    step_spans = {s.name: s for s in otlp.spans if s.name.startswith("service.step ")}
    expected_steps = {
        "service.step changes",
        "service.step newest_issue",
        "service.step comment_stamps",
        "service.step idle_check",
    }
    assert expected_steps <= set(step_spans)
    for name in expected_steps:
        assert step_spans[name].trace_id == round_span.trace_id
        assert step_spans[name].parent_span_id == round_span.span_id

    points = metric_points(otlp.payloads(OtlpSignal.METRICS), ROADMAP_STEP_SECONDS.name)
    recorded_steps = {
        (labels.get("row"), labels.get("lane"), labels.get("step")) for labels, _val in points
    }
    assert ("round", "intake", "changes") in recorded_steps
    assert ("round", "intake", "newest_issue") in recorded_steps
    assert ("round", "intake", "comment_stamps") in recorded_steps
    assert ("round", "intake", "idle_check") in recorded_steps
    assert ("intake", "intake", "listing") in recorded_steps

    # Idle check after the listing read sent no `state=open` listing request.
    assert not any("state=open" in " ".join(cmd) for cmd in github.calls)


def test_incremental_listing_read_exports_span_attributes_and_row_scope(
    tmp_path: Path,
    otlp: FakeCollector,
) -> None:
    """`IncrementalListing.read` exports `roadmap.listing read` with `repository`, `mode`,
    `issue_count`, and `lock_wait_seconds`, and counts `listing` under `round` outside a row and
    under the row name inside a row (#9199)."""
    listing = IncrementalListing(FileSnapshotStore(tmp_path / "snapshots"), clock=lambda: _NOW)
    issue = IssueRecord(
        number=42,
        title="Item",
        body="Body",
        state=GitHubState.OPEN,
        labels=("priority/p2-medium",),
        url=f"https://github.com/{_REPO}/issues/42",
        updated_at="2026-12-14T12:00:00Z",
    )

    with step_scope(row=ROUND_ROW, lane="intake"):
        listing.read(_REPO, lambda _query: [issue])
    with step_scope(row="intake", lane="intake"):
        listing.read(_REPO, lambda _query: [])

    listing_spans = [s for s in otlp.spans if s.name == "roadmap.listing read"]
    assert len(listing_spans) == 2
    first, second = listing_spans
    assert first.attributes.get("repository") == _REPO
    assert first.attributes.get("mode") == "full"
    assert int(first.attributes["issue_count"]) == 1
    assert float(first.attributes["lock_wait_seconds"]) >= 0.0
    assert second.attributes.get("repository") == _REPO
    assert second.attributes.get("mode") == "incremental"
    assert int(second.attributes["issue_count"]) == 1
    assert float(second.attributes["lock_wait_seconds"]) >= 0.0

    points = metric_points(otlp.payloads(OtlpSignal.METRICS), ROADMAP_STEP_SECONDS.name)
    listing_rows = [
        (labels.get("row"), labels.get("lane"), labels.get("step"))
        for labels, _val in points
        if labels.get("step") == "listing"
    ]
    assert listing_rows == [
        ("round", "intake", "listing"),
        ("intake", "intake", "listing"),
    ]


def test_open_items_from_listing_matches_state_open_read_without_extra_request(
    tmp_path: Path,
) -> None:
    """`open_items` of a store with an incremental listing returns the exact same open items as a
    store without a listing, without sending any `state=open` GitHub request (#9199)."""
    github_with = GitHubFake(_REPO)
    github_without = GitHubFake(_REPO)
    for gh in (github_with, github_without):
        gh.seed_issue(10, labels=("priority/p1-high", "status/ready"), body="Open 10")
        gh.seed_issue(
            11, labels=("priority/p2-medium", "status/new"), body="Closed 11", state="closed"
        )
        gh.seed_issue(12, labels=("priority/p2-medium", "status/new"), body="Open 12")

    listing = IncrementalListing(FileSnapshotStore(tmp_path / "snapshots"), clock=lambda: _NOW)
    with_listing = GitHubRoadmapStore(
        _REPO, runner=github_with, session=RunnerSession(github_with), listing=listing
    )
    without_listing = GitHubRoadmapStore(
        _REPO, runner=github_without, session=RunnerSession(github_without)
    )

    open_with = with_listing.open_items()
    open_without = without_listing.open_items()

    assert [item.number for item in open_with] == [item.number for item in open_without] == [10, 12]
    assert not any("state=open" in " ".join(cmd) for cmd in github_with.calls)
    assert any("state=open" in " ".join(cmd) for cmd in github_without.calls)


def test_step_name_and_instrument_description_include_round_steps_and_lane() -> None:
    """`StepName` holds the five round step names and `ROADMAP_STEP_SECONDS` names `lane` and a
    series count (#9199)."""
    required = {"changes", "newest_issue", "comment_stamps", "idle_check", "listing"}
    values = [step.value for step in StepName]

    assert required <= set(values)
    assert len(values) == len(set(values))
    assert all(
        " " not in value and value.isidentifier() and value == value.lower() for value in values
    )
    assert "lane" in ROADMAP_STEP_SECONDS.description
    assert "218" in ROADMAP_STEP_SECONDS.description
