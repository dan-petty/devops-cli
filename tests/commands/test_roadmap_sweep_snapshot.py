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
from devops_cli.config.settings import Settings
from devops_cli.github.item_label_times import ITEM_LABEL_TIMES_FILE
from devops_cli.roadmap import sweep
from devops_cli.roadmap.run import JobOutcome, JobRow, repo_clone_path
from devops_cli.roadmap.shared_state import SENTINEL_KEY
from devops_cli.roadmap.stores.listing_snapshot import reset_held_listings
from devops_cli.roadmap.stores.store import GitHubState, Item, RoadmapStore
from devops_cli.server.roadmap_reader import ValkeyReader
from devops_cli.telemetry import service_status
from devops_cli.telemetry.instruments import PROJECT_ITEMS
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.github_repository import GitHubFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessFake

pytestmark = pytest.mark.usefixtures("keyring_store", "clock")

REPO = "example/roadmap"
# A time after the `updated_at` that the fake gives each seeded issue, as GitHub writes it.
CHANGED = "2026-10-03T09:00:00Z"
# The most items whose label events one round of the metrics row reads (#3634).
READS_PER_ROUND = 20

# The two ways that issue 1 leaves the repository. No read of the changes shows either of them.
LEAVES = pytest.mark.parametrize(
    "leave",
    [
        pytest.param(lambda github: github.delete_issue(1), id="deleted"),
        pytest.param(
            lambda github: github.move_issue(1, to="example/other", as_number=9), id="transferred"
        ),
    ],
)


@pytest.fixture
def github(
    request: pytest.FixtureRequest,
    process_fake: ProcessFake,
    web: WebFake,
    config: Callable[..., Any],
    isolate_data_dir: Path,
    monkeypatch: Any,
) -> GitHubFake:
    """The one repository of `service.repos`, `REPO` or the parameter of the test, which answers
    `gh` and the GitHub session."""
    repo = getattr(request, "param", REPO)
    fake = GitHubFake(repo)
    fake.install(process_fake)
    fake.serve_session(web)
    config(service={"repos": [repo]})
    # The metrics job reads the clone that a sweep made before it (#11129).
    (repo_clone_path(isolate_data_dir, repo) / ".git").mkdir(parents=True)
    status = SimpleNamespace(ok=True)
    monkeypatch.setattr(service_status, "fetch_github_status", lambda: status)
    monkeypatch.setattr(service_status, "fetch_cloudflare_status", lambda: status)
    monkeypatch.setattr(service_status, "emit_service_status_telemetry", lambda *_: None)
    return fake


@pytest.fixture
def swept(monkeypatch: pytest.MonkeyPatch) -> list[dict[int, Item]]:
    """The open items that each sweep gave its row `recover`, which is the one row of the sweep
    here and is due in each run."""
    seen: list[dict[int, Item]] = []

    def read(store: RoadmapStore, **_: Any) -> JobOutcome:
        items = store.items()
        seen.append({item.number: item for item in items if item.state is GitHubState.OPEN})
        return JobOutcome()

    row = JobRow(name="recover", interval=timedelta(0), runner=read, first_run_due=True)
    monkeypatch.setattr(sweep, "SWEEP_ROWS", (row,))
    return seen


def _new_pod(*args: str) -> None:
    """Run the command as a new process on the volume of the earlier ones."""
    reset_held_listings()
    result = CliRunner().invoke(roadmap_app, list(args))
    assert (result.exit_code, result.exception) == (0, None), result.output


def _titles(swept: list[dict[int, Item]]) -> list[dict[int, str]]:
    """The titles of the open items that each sweep gave its row, by number."""
    return [{number: item.title for number, item in items.items()} for items in swept]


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
    github: GitHubFake, swept: list[dict[int, Item]]
) -> None:
    """The first sweep reads the whole listing. The second one reads the open issues and the changes
    after the watermark of the first, and no closed issue that did not change. Its rows see the
    retitled item and no closed item."""
    for number in (1, 2, 3):
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    _new_pod("sweep", "--repo", REPO)
    github.calls.clear()
    github.issues[2] |= {"title": "fix: new", "updated_at": CHANGED}
    github.close(3, "completed")
    github.issues[3]["updated_at"] = CHANGED

    _new_pod("sweep", "--repo", REPO)

    still_open, changes = _listings(github)
    assert "state=open" in still_open
    assert "since=2026-10-01T23:59:00Z" in changes
    assert _titles(swept) == [
        {3: "fix: 3", 2: "fix: 2", 1: "fix: 1"},
        {2: "fix: new", 1: "fix: 1"},
    ]


@LEAVES
def test_the_next_sweep_gives_its_rows_no_issue_that_left_the_repository(
    github: GitHubFake, swept: list[dict[int, Item]], leave: Callable[[GitHubFake], None]
) -> None:
    """The read of the changes does not show an issue that left, and the read of the open issues
    does not give it. A row that only submits a unit sends no request of the issue."""
    for number in (1, 2):
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    _new_pod("sweep", "--repo", REPO)
    leave(github)

    _new_pod("sweep", "--repo", REPO)
    _new_pod("sweep", "--repo", REPO)

    assert _titles(swept) == [{2: "fix: 2", 1: "fix: 1"}, {2: "fix: 2"}, {2: "fix: 2"}]


@LEAVES
def test_no_job_gives_the_read_api_an_issue_that_left_the_repository(
    github: GitHubFake,
    swept: list[dict[int, Item]],
    leave: Callable[[GitHubFake], None],
    roadmap_state_valkey: ValkeyCacheTier,
) -> None:
    """Each job writes its listing to the item read model, which the roadmap read API answers
    from. The first job of each kind after the issue left writes the model without it."""
    roadmap_state_valkey.client.set(SENTINEL_KEY, CHANGED)
    reader = ValkeyReader(Settings())
    for number in (1, 2):
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    _new_pod("sweep", "--repo", REPO)
    _new_pod("metrics")
    leave(github)
    listed: list[list[int]] = []
    for args in (("metrics",), ("sweep", "--repo", REPO), ("metrics",)):
        _new_pod(*args)
        listed.append([item.number for item in reader.list_items(REPO)])

    assert listed == [[2], [2], [2]]


@LEAVES
def test_the_next_metrics_run_counts_no_issue_that_left_the_repository(
    github: GitHubFake, leave: Callable[[GitHubFake], None], otlp: FakeCollector
) -> None:
    def counted() -> float:
        """The open items that a new pod of the metrics job counts."""
        _new_pod("metrics")
        points = otlp.points(PROJECT_ITEMS.name)
        return [value for attrs, value in points if attrs["state"] == "open"][-1]

    for number in (1, 2):
        github.seed_issue(number, f"fix: {number}", labels=("priority/p2-medium",))
    before = counted()
    leave(github)

    assert (before, counted()) == (2.0, 1.0)


@LEAVES
def test_the_parent_of_the_last_open_sub_issue_that_left_is_no_tracker_in_the_next_sweep(
    github: GitHubFake, swept: list[dict[int, Item]], leave: Callable[[GitHubFake], None]
) -> None:
    """GitHub corrects the sub-issue count of the parent and leaves its `updated_at`. Issue 3 has
    the newest change, so the read of the changes does not give the parent."""
    github.seed_issue(1, "fix: 1", labels=("priority/p2-medium",), parent=2)
    github.seed_issue(2, "fix: 2", labels=("priority/p2-medium",), sub_issues=1)
    github.seed_issue(3, "fix: 3", labels=("priority/p2-medium",))
    github.issues[3]["updated_at"] = CHANGED
    _new_pod("sweep", "--repo", REPO)
    leave(github)
    github.issues[2]["sub_issues_summary"] = {"total": 0, "completed": 0, "percent_completed": 0}

    _new_pod("sweep", "--repo", REPO)

    assert [items[2].is_tracker for items in swept] == [True, False]


def test_a_sweep_that_does_not_get_the_lock_reads_no_listing_and_keeps_no_file(
    github: GitHubFake,
    swept: list[dict[int, Item]],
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
    github: GitHubFake, swept: list[dict[int, Item]], isolate_data_dir: Path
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


@pytest.mark.parametrize("github", ["example/.github"], indirect=True)
def test_a_metrics_run_keeps_the_label_times_of_a_repository_whose_name_starts_with_a_dot(
    github: GitHubFake, isolate_data_dir: Path
) -> None:
    """`service.repos` accepts `owner/.github`, which GitHub accepts too."""
    github.seed_issue(1, "fix: 1", labels=("priority/p2-medium",))

    _new_pod("metrics")

    assert (isolate_data_dir / "roadmap" / github.repo / ITEM_LABEL_TIMES_FILE).is_file()
