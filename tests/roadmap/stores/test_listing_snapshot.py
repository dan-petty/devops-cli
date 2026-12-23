"""The snapshot of the issue listing that intake keeps between runs, and the incremental read of the
issues changed since it (#4448). The snapshot keys to the schema of the issue record (#3670).
"""

from __future__ import annotations

import dataclasses
import functools
import logging
import os
import threading
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import pytest

from devops_cli.config.metadata import ProjectMetadata, load_project_metadata
from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.exceptions.security import SecurityError
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.listing_snapshot import (
    FULL_LISTING,
    LISTING_SCHEMA_KEY,
    OPEN_LISTING,
    FileSnapshotStore,
    IncrementalListing,
    ListingSnapshot,
    merged,
    reset_held_listings,
    snapshot_of,
)
from devops_cli.roadmap.stores.store import GitHubState, IssueRecord
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.roadmap_github_store import REPO, RecordedGh, issue_payload
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

STARTED = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
REPOSITORY_URL = f"https://api.github.com/repos/{REPO}"
FULL = f"/repos/{REPO}/issues?state=all&per_page=100"
OPEN = f"/repos/{REPO}/issues?state=open&per_page=100"


def _since(at: str) -> str:
    """The path of the read of the issues changed since `at`, newest change first."""
    return f"/repos/{REPO}/issues?state=all&sort=updated&direction=desc&since={at}&per_page=100"


def _issue(number: int, *, updated: str = "2026-01-01T09:00:00Z", **changes: Any) -> Any:
    """Issue `number` as the listing gives it, last changed at `updated`."""
    return issue_payload(
        number, updated_at=updated, repository_url=REPOSITORY_URL, body="Text", **changes
    )


def _store(root: Path, *, at: datetime = STARTED, **options: Any) -> GitHubRoadmapStore:
    """A store that reads its listing at `at` through the snapshot that `root` holds, with the
    other `options` of the listing."""
    listing = IncrementalListing(FileSnapshotStore(root), clock=lambda: at, **options)
    return GitHubRoadmapStore(
        REPO, runner=RecordedGh({}), session=get_github_session(), listing=listing
    )


def _kept(root: Path) -> ListingSnapshot:
    kept = FileSnapshotStore(root).load(REPO)
    assert kept is not None
    return kept


def _queries(github_api: GitHubApiFake) -> list[dict[str, str]]:
    """The query of each request sent, in order."""
    return [dict(request.url.params) for request in github_api.sent]


def _first_run(github_api: GitHubApiFake, root: Path, *issues: Any) -> None:
    """Read the whole listing of `issues` once, which keeps the first snapshot. The open ones stay
    open for the next run."""
    github_api.route("GET", FULL, github_json(list(issues)))
    still_open = [issue for issue in issues if issue["state"] == "open"]
    github_api.route("GET", OPEN, github_json(still_open))
    _store(root).issues()
    github_api.sent.clear()


def test_a_run_with_no_snapshot_reads_the_whole_listing_and_keeps_it(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    github_api.route("GET", FULL, github_json([_issue(n) for n in (3, 2, 1)]))
    numbers = [issue.number for issue in _store(tmp_path).issues()]
    kept = _kept(tmp_path)
    assert (numbers, _queries(github_api), [i.number for i in kept.issues], kept.full_at) == (
        [3, 2, 1],
        [{"state": "all", "per_page": "100"}],
        [3, 2, 1],
        STARTED,
    )


def test_a_later_run_reads_only_the_issues_changed_since_the_watermark(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """120 issues are kept, 100 of them closed; the 20 open ones change. The run sends one request
    of the open issues and one of the changes, and each changed issue replaces its record."""
    _first_run(
        github_api,
        tmp_path,
        *(_issue(n, state="closed") for n in range(120, 20, -1)),
        *(_issue(n) for n in range(20, 0, -1)),
    )
    changed = [
        _issue(n, updated="2026-01-01T10:30:00Z", title=f"new title {n}") for n in range(20, 0, -1)
    ]
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json(changed))
    issues = _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()
    titles = {issue.number: issue.title for issue in issues}
    assert (_queries(github_api), len(issues), titles[20], titles[21] == titles[120]) == (
        [
            {"state": "open", "per_page": "100"},
            {
                "state": "all",
                "sort": "updated",
                "direction": "desc",
                "since": "2026-01-01T08:59:00Z",
                "per_page": "100",
            },
        ],
        120,
        "new title 20",
        True,
    )


def test_an_unchanged_issue_comes_from_the_snapshot_and_is_not_read_again(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """The record of a closed issue that GitHub did not list as changed is the one the snapshot
    holds, so its body is not parsed again."""
    _first_run(github_api, tmp_path, _issue(2), _issue(1, state="closed"))
    kept = _kept(tmp_path)
    edited = kept.model_copy(
        update={"issues": tuple(i.model_copy(update={"body": "kept"}) for i in kept.issues)}
    )
    FileSnapshotStore(tmp_path).save(edited)
    reset_held_listings()  # the later run is a new process
    github_api.route(
        "GET",
        _since("2026-01-01T08:59:00Z"),
        github_json([_issue(2, updated="2026-01-01T10:30:00Z")]),
    )
    bodies = {i.number: i.body for i in _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()}
    assert bodies == {2: "Text", 1: "kept"}


@pytest.mark.parametrize(
    ("started", "newest", "watermark"),
    [
        # An issue changed during the read: the start of the read, less the overlap.
        (STARTED, "2026-01-01T10:00:30Z", "2026-01-01T09:59:00+00:00"),
        # The local clock is ahead of GitHub's: GitHub's newest change, less the overlap.
        (STARTED + timedelta(minutes=10), "2026-01-01T10:00:00Z", "2026-01-01T09:59:00+00:00"),
    ],
)
def test_the_watermark_is_the_earlier_of_the_start_and_the_newest_change_less_a_minute(
    github_api: GitHubApiFake, tmp_path: Path, started: datetime, newest: str, watermark: str
) -> None:
    github_api.route("GET", FULL, github_json([_issue(2, updated=newest), _issue(1)]))
    _store(tmp_path, at=started).issues()
    assert _kept(tmp_path).watermark.isoformat() == watermark


def test_a_new_package_version_with_the_same_record_schema_reads_only_the_changes(
    github_api: GitHubApiFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A release that keeps the schema of the issue record keeps the snapshot: the run after it
    reads from the watermark, not the whole listing (#3670)."""
    real = load_project_metadata()

    def released(version: str) -> None:
        # Cached, as the real reader is, so the reset of the metadata cache after the test runs.
        @functools.cache
        def metadata(*_: Any) -> ProjectMetadata:
            return dataclasses.replace(real, version=version)

        monkeypatch.setattr("devops_cli.config.metadata.load_project_metadata", metadata)

    released("1.0.0")
    _first_run(github_api, tmp_path, _issue(2), _issue(1))
    released("2.0.0")
    github_api.route(
        "GET",
        _since("2026-01-01T08:59:00Z"),
        github_json([_issue(3, updated="2026-01-01T10:30:00Z")]),
    )
    numbers = [i.number for i in _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()]
    assert (_queries(github_api), numbers) == (
        [
            {"state": "open", "per_page": "100"},
            {
                "state": "all",
                "sort": "updated",
                "direction": "desc",
                "since": "2026-01-01T08:59:00Z",
                "per_page": "100",
            },
        ],
        [3, 2, 1],
    )


@pytest.mark.parametrize(
    ("later", "changes"),
    [
        ({"full": True}, "the flag"),
        ({"schema_key": "0123456789abcdef"}, "another record schema"),
        ({"at": STARTED + timedelta(hours=25)}, "an old full read"),
    ],
)
def test_the_whole_listing_is_read_again_and_replaces_the_snapshot(
    github_api: GitHubApiFake, tmp_path: Path, later: dict[str, Any], changes: str
) -> None:
    """`--full`, a snapshot of records with another schema, and a snapshot whose last full read
    is older than a day are read in full, not from the watermark."""
    _first_run(github_api, tmp_path, _issue(2), _issue(1))
    github_api.route("GET", FULL, github_json([_issue(3), _issue(1)]))
    numbers = [i.number for i in _store(tmp_path, **later).issues()]
    assert (_queries(github_api), numbers, [i.number for i in _kept(tmp_path).issues]) == (
        [{"state": "all", "per_page": "100"}],
        [3, 1],
        [3, 1],
    ), changes


def test_a_snapshot_that_cannot_be_read_is_reported_and_read_again_in_full(
    github_api: GitHubApiFake, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = FileSnapshotStore(tmp_path).path(REPO)
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    github_api.route("GET", FULL, github_json([_issue(1)]))
    with caplog.at_level(logging.WARNING):
        numbers = [i.number for i in _store(tmp_path).issues()]
    assert (numbers, [i.number for i in _kept(tmp_path).issues], str(path) in caplog.text) == (
        [1],
        [1],
        True,
    )


def test_a_directory_in_place_of_the_snapshot_is_reported_and_the_run_reads_in_full(
    github_api: GitHubApiFake, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The read and the write of the snapshot both fail, and the run still returns the whole
    listing."""
    path = FileSnapshotStore(tmp_path).path(REPO)
    path.mkdir(parents=True)
    github_api.route("GET", FULL, github_json([_issue(1)]))
    with caplog.at_level(logging.WARNING):
        numbers = [i.number for i in _store(tmp_path).issues()]
    reports = [r.getMessage() for r in caplog.records if str(path) in r.getMessage()]
    assert (numbers, [r.split(str(path))[0] for r in reports], path.is_dir()) == (
        [1],
        [
            "Intake reads the whole issue listing, because it cannot read the snapshot ",
            "Intake did not keep the snapshot ",
        ],
        True,
    )


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes into a read-only directory")
def test_a_failed_snapshot_write_keeps_the_old_snapshot_and_is_reported(
    github_api: GitHubApiFake, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _first_run(github_api, tmp_path, _issue(1))
    path = FileSnapshotStore(tmp_path).path(REPO)
    before = path.read_bytes()
    github_api.route(
        "GET",
        _since("2026-01-01T08:59:00Z"),
        github_json([_issue(2, updated="2026-01-01T10:30:00Z")]),
    )
    path.parent.chmod(0o500)
    try:
        with caplog.at_level(logging.WARNING):
            numbers = [i.number for i in _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()]
    finally:
        path.parent.chmod(0o700)
    assert (numbers, path.read_bytes() == before, str(path) in caplog.text) == ([2, 1], True, True)


def test_a_sub_issue_that_joins_or_leaves_a_parent_moves_the_count_of_the_parent(
    github_api: GitHubApiFake, tmp_path: Path
) -> None:
    """GitHub does not move the `updated_at` of a parent when a sub-issue joins it, so the
    changed sub-issue moves the count of its closed parent: #11 joins #10, and #13 leaves #12. The
    read of the open issues gives the count of an open parent."""
    _first_run(
        github_api,
        tmp_path,
        _issue(13, parent_issue_url=f"{REPOSITORY_URL}/issues/12"),
        _issue(12, state="closed", sub_issues_summary={"total": 1}),
        _issue(11),
        _issue(10, state="closed", sub_issues_summary={"total": 2}),
    )
    changed = [
        _issue(13, updated="2026-01-01T10:30:00Z"),
        _issue(11, updated="2026-01-01T10:30:00Z", parent_issue_url=f"{REPOSITORY_URL}/issues/10"),
    ]
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json(changed))
    issues = _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()
    assert {i.number: (i.parent, i.sub_issues) for i in issues} == {
        13: (None, 0),
        12: (None, 0),
        11: (10, 0),
        10: (None, 3),
    }


def test_merged_moves_completed_count_when_a_sub_issue_closes() -> None:
    held = [
        _record(10, sub_issues=2, sub_issues_completed=0),
        _record(11, state=GitHubState.OPEN, parent=10),
    ]
    changed = [_record(11, state=GitHubState.CLOSED, parent=10)]
    result = merged(held, changed)
    assert (result[10].sub_issues, result[10].sub_issues_completed) == (2, 1)


def test_merged_moves_completed_count_back_when_a_sub_issue_reopens() -> None:
    held = [
        _record(10, sub_issues=2, sub_issues_completed=2),
        _record(11, state=GitHubState.CLOSED, parent=10),
    ]
    changed = [_record(11, state=GitHubState.OPEN, parent=10)]
    result = merged(held, changed)
    assert (result[10].sub_issues, result[10].sub_issues_completed) == (2, 1)


def test_merged_moves_both_counts_when_a_closed_sub_issue_joins_a_parent() -> None:
    held = [
        _record(10, sub_issues=2, sub_issues_completed=1),
        _record(12, state=GitHubState.CLOSED, parent=None),
    ]
    changed = [_record(12, state=GitHubState.CLOSED, parent=10)]
    result = merged(held, changed)
    assert (result[10].sub_issues, result[10].sub_issues_completed) == (3, 2)


def test_merged_moves_both_counts_when_a_closed_sub_issue_leaves_a_parent() -> None:
    held = [
        _record(10, sub_issues=2, sub_issues_completed=1),
        _record(12, state=GitHubState.CLOSED, parent=10),
    ]
    changed = [_record(12, state=GitHubState.CLOSED, parent=None)]
    result = merged(held, changed)
    assert (result[10].sub_issues, result[10].sub_issues_completed) == (1, 0)


def test_incremental_listing_read_sends_two_requests_when_three_issues_change() -> None:
    parent = _record(10, state=GitHubState.CLOSED, sub_issues=2, sub_issues_completed=0)
    sub11 = _record(11, state=GitHubState.OPEN, parent=10)
    sub12 = _record(12, state=GitHubState.OPEN, parent=10)
    sub13 = _record(13, state=GitHubState.CLOSED, parent=None)
    store = CountingStore(
        snapshot_of(
            REPO,
            {i.number: i for i in (parent, sub11, sub12, sub13)},
            schema_key=LISTING_SCHEMA_KEY,
            full_at=STARTED,
            started=STARTED,
        )
    )
    changed = [
        _record(11, title="One", state=GitHubState.CLOSED, parent=10),
        _record(12, title="Two", state=GitHubState.OPEN, parent=10),
        _record(13, title="Three", state=GitHubState.CLOSED, parent=10),
    ]
    calls = 0

    def read_issues(query: str) -> list[IssueRecord]:
        nonlocal calls
        assert query != FULL_LISTING
        calls += 1
        return changed[1:2] if query == OPEN_LISTING else changed

    result = _listing(store).read(REPO, read_issues)
    assert (calls, result[11].title, result[12].title, result[13].title) == (
        2,
        "One",
        "Two",
        "Three",
    )
    assert (result[10].sub_issues, result[10].sub_issues_completed) == (3, 2)


def test_a_repository_name_that_climbs_out_of_the_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SecurityError, match="Path traversal detected in Repository"):
        FileSnapshotStore(tmp_path).path("../outside")


@dataclasses.dataclass
class CountingStore:
    """A snapshot store in memory that counts its `load` and `save` calls."""

    kept: ListingSnapshot | None = None
    loads: int = 0
    saves: list[ListingSnapshot] = dataclasses.field(default_factory=list)

    def load(self, repo: str) -> ListingSnapshot | None:
        self.loads += 1
        return self.kept

    def save(self, snapshot: ListingSnapshot) -> None:
        self.saves.append(snapshot)
        self.kept = snapshot


@dataclasses.dataclass
class RefreshingStore(CountingStore):
    """A store with a shared tier: it can renew its shared copy with no write of the whole file."""

    refreshed: list[ListingSnapshot] = dataclasses.field(default_factory=list)

    def refresh(self, snapshot: ListingSnapshot) -> None:
        self.refreshed.append(snapshot)


def _record(
    number: int,
    *,
    title: str = "Title",
    body: str = "Text",
    state: GitHubState = GitHubState.OPEN,
    parent: int | None = None,
    sub_issues: int = 0,
    sub_issues_completed: int = 0,
) -> IssueRecord:
    return IssueRecord(
        number=number,
        title=title,
        url=f"https://github.com/{REPO}/issues/{number}",
        state=state,
        body=body,
        updated_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        parent=parent,
        sub_issues=sub_issues,
        sub_issues_completed=sub_issues_completed,
    )


def _seeded(repo: str = REPO) -> CountingStore:
    """A store that keeps a fit snapshot of the open issue 2 and the closed issue 1 of `repo`."""
    listed = {2: _record(2), 1: _record(1, state=GitHubState.CLOSED)}
    return CountingStore(
        snapshot_of(repo, listed, schema_key=LISTING_SCHEMA_KEY, full_at=STARTED, started=STARTED)
    )


def _listing(store: CountingStore) -> IncrementalListing:
    return IncrementalListing(store, clock=lambda: STARTED + timedelta(minutes=5))


def _nothing_changed(query: str) -> list[IssueRecord]:
    """The open issues of `_seeded` as they were, and no change."""
    assert query != FULL_LISTING
    return [_record(2)] if query == OPEN_LISTING else []


def _retitled(query: str) -> list[IssueRecord]:
    """The open issue of `_seeded` with a new title, in both reads."""
    assert query != FULL_LISTING
    return [_record(2, title="New title")]


def test_a_second_listing_of_the_process_starts_from_the_snapshot_that_the_first_one_held() -> None:
    """The lanes of a repository share one parsed snapshot: the store of the second listing is
    not asked, and the record of a closed issue is the object of the first read."""
    first, second = _seeded(), _seeded()
    one = _listing(first).read(REPO, _nothing_changed)
    two = _listing(second).read(REPO, _nothing_changed)
    assert (first.loads, second.loads) == (1, 0)
    assert (two[1] is one[1], two == one, list(two)) == (True, True, [2, 1])


def test_a_read_with_no_change_saves_nothing_and_a_changed_record_is_saved_once() -> None:
    first, second = _seeded(), _seeded()
    listing = _listing(first)
    listing.read(REPO, _nothing_changed)
    listing.read(REPO, _nothing_changed)
    assert (first.loads, len(first.saves)) == (1, 0)
    listing.read(REPO, _retitled)
    assert len(first.saves) == 1
    again = _listing(second).read(REPO, _retitled)
    assert (second.loads, len(second.saves), again[2].title) == (0, 0, "New title")


def test_a_read_with_no_change_renews_the_shared_copy_and_writes_no_file() -> None:
    """The shared tier checks the visibility of the repository and renews its copy at each round
    of a lane (#6611), so a quiet repository keeps that check, with no load and no file write."""
    store = RefreshingStore(_seeded().kept)
    listing = _listing(store)
    listing.read(REPO, _nothing_changed)
    listing.read(REPO, _nothing_changed)
    assert (store.loads, len(store.saves), len(store.refreshed)) == (1, 0, 2)
    listing.read(REPO, _retitled)
    assert (len(store.saves), len(store.refreshed)) == (1, 2)


@pytest.mark.parametrize(
    ("opened", "changed", "expected"),
    [
        # An open issue that neither read gives was deleted or transferred.
        pytest.param([], [], {1: "closed"}, id="left"),
        # An issue that closed before the reads is a change.
        pytest.param([], [(2, "closed")], {2: "closed", 1: "closed"}, id="closed"),
        # An issue that closes, opens or reopens between the two reads: the later read wins.
        pytest.param([2], [(2, "closed")], {2: "closed", 1: "closed"}, id="closes-between"),
        pytest.param([2], [(3, "open")], {3: "open", 2: "open", 1: "closed"}, id="opens-between"),
        pytest.param([2], [(1, "open")], {2: "open", 1: "open"}, id="reopens-between"),
    ],
)
def test_the_open_read_and_then_the_changes_give_the_open_issues(
    opened: list[int], changed: list[tuple[int, str]], expected: dict[int, str]
) -> None:
    """The snapshot holds the open issue 2 and the closed issue 1 (#11118)."""
    store = _seeded()
    queries: list[str] = []

    def read(query: str) -> list[IssueRecord]:
        queries.append(query)
        if query == OPEN_LISTING:
            return [_record(number) for number in opened]
        return [_record(number, state=GitHubState(state)) for number, state in changed]

    listed = _listing(store).read(REPO, read)

    assert store.kept is not None
    kept = {issue.number: issue.state.value for issue in store.kept.issues}
    assert (queries[0], queries[1].partition("&since=")[0], len(queries)) == (
        OPEN_LISTING,
        "state=all&sort=updated&direction=desc",
        2,
    )
    assert ({n: issue.state.value for n, issue in listed.items()}, kept) == (expected, expected)


_CLOSED_SUB: Final = _record(11, state=GitHubState.CLOSED, parent=10)
_OPEN_SUB: Final = _record(11, parent=10)
_ALONE: Final = _record(11)


@pytest.mark.parametrize(
    ("held", "opened", "changed", "at_open_read", "expected"),
    [
        # The open read has the change, so the count of the parent does not move again.
        pytest.param(_OPEN_SUB, None, _CLOSED_SUB, (2, 1), (2, 1), id="closed-before"),
        pytest.param(_ALONE, _OPEN_SUB, _OPEN_SUB, (3, 0), (3, 0), id="joined-before"),
        # Only the read of the changes has the change, so it moves the count one time.
        pytest.param(_OPEN_SUB, _OPEN_SUB, _CLOSED_SUB, (2, 0), (2, 1), id="closes-between"),
        pytest.param(_CLOSED_SUB, None, _OPEN_SUB, (2, 2), (2, 1), id="reopens-between"),
        pytest.param(None, None, _OPEN_SUB, (2, 0), (3, 0), id="opens-between"),
        pytest.param(_ALONE, _ALONE, _OPEN_SUB, (2, 0), (3, 0), id="joins-between"),
        pytest.param(_OPEN_SUB, _OPEN_SUB, _ALONE, (2, 0), (1, 0), id="leaves-between"),
    ],
)
def test_the_count_of_an_open_parent_moves_only_by_the_changes_after_the_open_read(
    held: IssueRecord | None,
    opened: IssueRecord | None,
    changed: IssueRecord,
    at_open_read: tuple[int, int],
    expected: tuple[int, int],
) -> None:
    """The open read gives the counts of the open parent 10 at that time (#11118)."""
    total, completed = at_open_read
    parent = _record(10, sub_issues=total, sub_issues_completed=completed)
    listed = {issue.number: issue for issue in (held, _record(10, sub_issues=2)) if issue}
    store = CountingStore(
        snapshot_of(REPO, listed, schema_key=LISTING_SCHEMA_KEY, full_at=STARTED, started=STARTED)
    )
    still_open = [issue for issue in (opened, parent) if issue]

    read = _listing(store).read(REPO, lambda q: still_open if q == OPEN_LISTING else [changed])

    assert (read[10].sub_issues, read[10].sub_issues_completed) == expected
    assert read[11] == changed


def test_the_count_of_a_closed_parent_moves_one_time_for_a_change_in_both_reads() -> None:
    """No read gives the closed parent 10. Issue 11 joined it before the open read, so the two
    reads give the same change."""
    parent = _record(10, state=GitHubState.CLOSED, sub_issues=2, sub_issues_completed=2)
    listed = {11: _ALONE, 10: parent}
    store = CountingStore(
        snapshot_of(REPO, listed, schema_key=LISTING_SCHEMA_KEY, full_at=STARTED, started=STARTED)
    )

    read = _listing(store).read(REPO, lambda _: [_OPEN_SUB])

    assert (read[10].sub_issues, read[10].sub_issues_completed) == (3, 2)


@pytest.mark.parametrize("failed", [1, 2])
def test_a_failed_page_of_the_open_read_leaves_the_snapshot_as_it_was(
    github_api: GitHubApiFake, tmp_path: Path, failed: int
) -> None:
    """A page that fails ends the run with an error. The run keeps no part of the read, so no
    issue goes out of the snapshot, and the next run reads from the same watermark."""
    _first_run(github_api, tmp_path, _issue(2), _issue(1))
    before = _kept(tmp_path)
    second = f"{OPEN}&after=cursor"
    link = {"Link": f'<https://api.github.com{second}>; rel="next"'}
    refused = github_json({"message": "Not Found"}, status=404)
    page = refused if failed == 1 else github_json([_issue(2)], headers=link)
    github_api.route("GET", OPEN, page)
    github_api.route("GET", second, refused)

    with pytest.raises(GitHubNotFoundError, match="state=open"):
        _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()

    github_api.route("GET", OPEN, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json([]))
    numbers = [i.number for i in _store(tmp_path, at=STARTED + timedelta(hours=1)).issues()]
    assert (_kept(tmp_path) == before, numbers) == (True, [2, 1])


def test_a_full_read_reads_the_whole_listing_and_holds_it() -> None:
    first, second = _seeded(), _seeded()
    whole = [_record(3, state=GitHubState.CLOSED), _record(1, state=GitHubState.CLOSED)]
    full = IncrementalListing(first, full=True, clock=lambda: STARTED + timedelta(minutes=5))
    full.read(REPO, lambda query: whole if query == FULL_LISTING else [])
    listed = _listing(second).read(REPO, lambda query: [])
    assert (first.loads, len(first.saves), second.loads, list(listed)) == (0, 1, 0, [3, 1])


def test_the_snapshot_that_the_process_holds_is_read_in_full_when_it_is_too_old() -> None:
    store = _seeded()
    old = IncrementalListing(store, clock=lambda: STARTED + timedelta(hours=25))
    queries: list[str] = []

    def read(query: str) -> list[IssueRecord]:
        queries.append(query)
        return [_record(3)]

    old.read(REPO, read)
    assert (queries, len(store.saves)) == ([FULL_LISTING], 1)


def test_the_reads_of_two_repositories_do_not_wait_for_each_other() -> None:
    """The first read holds the lock of its repository inside `read_issues`; the read of the
    other repository ends before the first one is released."""
    other = "example-org/other"
    inside, release = threading.Event(), threading.Event()
    first, second = _seeded(), _seeded(other)

    def slow(query: str) -> list[IssueRecord]:
        inside.set()
        assert release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        return []

    blocked = threading.Thread(target=_listing(first).read, args=(REPO, slow))
    blocked.start()
    try:
        assert inside.wait(THREAD_HANDOFF_BOUND_SECONDS)
        done: list[dict[int, IssueRecord]] = []
        reader = threading.Thread(
            target=lambda: done.append(_listing(second).read(other, _nothing_changed))
        )
        reader.start()
        reader.join(THREAD_HANDOFF_BOUND_SECONDS)
        finished = not reader.is_alive()
    finally:
        release.set()
        blocked.join(THREAD_HANDOFF_BOUND_SECONDS)
    assert (finished, [list(listed) for listed in done]) == (True, [[2, 1]])


def test_the_reads_of_one_repository_run_one_after_the_other() -> None:
    inside, release = threading.Event(), threading.Event()
    first, second = _seeded(), _seeded()

    def slow(query: str) -> list[IssueRecord]:
        inside.set()
        assert release.wait(THREAD_HANDOFF_BOUND_SECONDS)
        return []

    blocked = threading.Thread(target=_listing(first).read, args=(REPO, slow))
    blocked.start()
    try:
        assert inside.wait(THREAD_HANDOFF_BOUND_SECONDS)
        reader = threading.Thread(target=_listing(second).read, args=(REPO, _nothing_changed))
        reader.start()
        reader.join(0.3)
        waiting = reader.is_alive()
    finally:
        release.set()
        blocked.join(THREAD_HANDOFF_BOUND_SECONDS)
    reader.join(THREAD_HANDOFF_BOUND_SECONDS)
    assert (waiting, reader.is_alive(), second.loads) == (True, False, 0)


def test_a_save_makes_no_text_of_the_json_and_the_file_loads_back(tmp_path: Path) -> None:
    """A body with a character above U+FFFF makes Python hold the whole JSON text at 4 bytes for
    each character, so the save writes the bytes of the serializer: its peak stays under 3 times
    the size of the file."""
    body = "x" * 20_000 + "\N{GRINNING FACE}"
    listed = {number: _record(number, body=body) for number in range(100, 0, -1)}
    snapshot = snapshot_of(
        REPO, listed, schema_key=LISTING_SCHEMA_KEY, full_at=STARTED, started=STARTED
    )
    store = FileSnapshotStore(tmp_path)
    tracemalloc.start()
    try:
        store.save(snapshot)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    size = store.path(REPO).stat().st_size
    assert size > 2_000_000
    assert (peak < 3 * size, store.load(REPO) == snapshot) == (True, True), (peak, size)


def test_local_snapshot_discards_unknown_job_record_key(tmp_path: Path) -> None:
    """A saved snapshot holding a removed `job_record` key such as `stage.restage` loads and
    drops the unknown key while keeping known keys (#8449)."""
    import json

    from devops_cli.roadmap.stores.store import RefineRecordKey

    payload = {
        "repo": REPO,
        "schema_key": LISTING_SCHEMA_KEY,
        "full_at": STARTED.isoformat(),
        "watermark": STARTED.isoformat(),
        "issues": [
            {
                "number": 1,
                "title": "t",
                "url": "https://example.com/1",
                "job_record": {"stage.restage": "{}", "refine.next_step": "ready"},
            }
        ],
    }
    store = FileSnapshotStore(tmp_path)
    path = store.path(REPO)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = store.load(REPO)

    assert loaded is not None
    assert loaded.issues[0].job_record == {RefineRecordKey.NEXT_STEP: "ready"}
