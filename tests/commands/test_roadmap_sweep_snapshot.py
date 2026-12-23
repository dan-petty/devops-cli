"""What `devops roadmap sweep` and `devops roadmap metrics` keep between their pods: the snapshot
of the issue listing and the label times of the open items (#11118).

Each test runs the command on the GitHub fake, and `_new_pod` stands for a pod that starts with the
same volume.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from devops_cli.commands.roadmap import app as roadmap_app
from devops_cli.roadmap import sweep
from devops_cli.roadmap.run import JobOutcome, JobRow
from devops_cli.roadmap.stores.listing_snapshot import reset_held_listings
from devops_cli.roadmap.stores.store import GitHubState, RoadmapStore
from devops_cli.telemetry import service_status
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.process import ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store", "clock")

REPO = "example/roadmap"
# A time after the `updated_at` that the fake gives each seeded issue, as GitHub writes it.
CHANGED = "2026-10-03T09:00:00Z"
# The most items whose label events one round of the metrics row reads (#3634).
READS_PER_ROUND = 20


@pytest.fixture
def github(
    process_fake: ProcessFake, web: WebFake, config: Callable[..., Any], monkeypatch: Any
) -> GitHubFake:
    """The one repository of `service.repos`, which answers `gh` and the GitHub session."""
    fake = GitHubFake(REPO)
    fake.install(process_fake)
    fake.serve_session(web)
    config(service={"repos": [REPO]})
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)
    return fake


@pytest.fixture
def swept(monkeypatch: pytest.MonkeyPatch) -> list[dict[int, str]]:
    """The titles of the open items that each sweep gave its row `recover`, which is the one row
    of the sweep here and is due in each run."""
    seen: list[dict[int, str]] = []

    def read(store: RoadmapStore, **_: Any) -> JobOutcome:
        items = store.items()
        seen.append({item.number: item.title for item in items if item.state is GitHubState.OPEN})
        return JobOutcome()

    row = JobRow(name="recover", interval=timedelta(0), runner=read, first_run_due=True)
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))
    return seen


def _new_pod(*args: str) -> None:
    """Run the command as a new process on the volume of the earlier ones."""
    reset_held_listings()
    result = CliRunner().invoke(roadmap_app, list(args))
    assert (result.exit_code, result.exception) == (0, None), result.output


def _listings(github: GitHubFake) -> list[str]:
    """Each read of the listing of the issues that the fake answered, by its query, in order."""
    prefix = f"repos/{REPO}/issues?"
    paths = [arg for args in github.calls for arg in args if arg.startswith(prefix)]
    return [path.removeprefix(prefix) for path in paths if "sort=created" not in path]


def _label_event_reads(github: GitHubFake) -> list[int]:
    """The number of each issue whose label events the fake gave, in order."""
    parts = [arg.split("?")[0].split("/") for args in github.calls for arg in args]
    return [int(part[4]) for part in parts if part[3:4] == ["issues"] and part[5:] == ["events"]]


def test_a_second_sweep_reads_only_the_issues_that_changed(
    github: GitHubFake, swept: list[dict[int, str]]
) -> None:
    """The first sweep reads the whole listing. The second one sends one listing request, with the
    watermark of the first, and its rows see the retitled item and no closed item."""
    for number in (1, 2, 3):
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    _new_pod("sweep", "--repo", REPO)
    github.calls.clear()
    github.issues[2] |= {"title": "fix: new", "updated_at": CHANGED}
    github.close(3, "completed")
    github.issues[3]["updated_at"] = CHANGED

    _new_pod("sweep", "--repo", REPO)

    (query,) = _listings(github)
    assert "since=2026-10-01T23:59:00Z" in query
    assert swept == [{3: "fix: 3", 2: "fix: 2", 1: "fix: 1"}, {2: "fix: new", 1: "fix: 1"}]


def test_a_sweep_that_does_not_get_the_lock_reads_no_listing_and_keeps_no_file(
    github: GitHubFake,
    swept: list[dict[int, str]],
    isolate_data_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The snapshot of a repository is read and written only by the sweep that holds its lock, so
    two sweep pods of one repository do not write one file at the same time."""
    github.seed_issue(1, "fix: 1", labels=("priority/p2-medium",))
    held = MagicMock()
    held.lock.return_value.acquire.return_value = False
    monkeypatch.setattr(sweep, "_resolve_state_client", lambda _client: held)

    _new_pod("sweep", "--repo", REPO)

    assert (swept, github.calls, list(isolate_data_dir.rglob("*.json"))) == ([], [], [])


def test_the_two_jobs_keep_their_snapshots_in_two_files(
    github: GitHubFake, swept: list[dict[int, str]], isolate_data_dir: Path
) -> None:
    """The sweep and the metrics job can run at the same time, so each one has its own file."""
    github.seed_issue(1, "fix: 1", labels=("priority/p2-medium",))
    _new_pod("sweep", "--repo", REPO)
    _new_pod("metrics")

    kept = sorted((isolate_data_dir / "roadmap").glob("listing*/**/*.json"))
    assert [path.relative_to(isolate_data_dir / "roadmap").as_posix() for path in kept] == [
        f"listing-metrics/{REPO}.json",
        f"listing-sweep/{REPO}.json",
    ]


def test_a_second_metrics_run_reads_the_label_events_of_the_changed_item_only(
    github: GitHubFake,
) -> None:
    """The label times of an item whose `updated_at` did not change come from the record of the
    first run."""
    for number in (1, 2, 3):
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    _new_pod("metrics")
    first = _label_event_reads(github)
    github.calls.clear()
    github.issues[2]["updated_at"] = CHANGED

    _new_pod("metrics")

    assert (sorted(first), _label_event_reads(github)) == ([1, 2, 3], [2])


def test_a_metrics_run_reads_the_label_events_of_20_items_at_most(github: GitHubFake) -> None:
    """With 25 open items and no record, a run reads the label events of 20 of them, and the next
    run those of the other 5."""
    numbers = list(range(1, READS_PER_ROUND + 6))
    for number in numbers:
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    _new_pod("metrics")
    first = _label_event_reads(github)

    _new_pod("metrics")

    assert (len(first), sorted(_label_event_reads(github))) == (READS_PER_ROUND, numbers)
