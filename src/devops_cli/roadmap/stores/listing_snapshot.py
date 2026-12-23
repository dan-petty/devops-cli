"""The snapshot of a repository's issue listing that intake keeps between runs (#4448, #3670).

A full read of `state=all` costs one request for each 100 issues and a parse of each body. A CLI
run is a new process, so the conditional answers of the GitHub session (#1692) are gone at its
start; the Service sends each page again in each intake round, and a 304 answer passes the rate
limiter too. With a snapshot, a run reads only the issues and pull requests that GitHub changed
since the snapshot's watermark, through the `since` parameter of the REST listing, and the open
issues, and keeps the parsed record of every other issue. GitHub stays the source of truth (ADR
0042): the snapshot is a copy of the listing that any run can drop and read again in full.

A run reads the whole listing when no snapshot is kept, when the snapshot cannot be read, when
its records have another schema than `IssueRecord` (`LISTING_SCHEMA_KEY`), when its last full read
is older than `DEFAULT_ROADMAP_INTAKE_SNAPSHOT_MAX_AGE_HOURS`, and on `--full`. The full read
removes an issue that left the repository, and a change that moved no `updated_at`. A release that
keeps the schema keeps the snapshot.

An issue that left the repository, deleted or transferred, is in no read of the changes. So a run
that has a snapshot reads the open issues too, one request for each 100 (#11118). A held open issue
that neither read gives left the repository, and its record goes out before a caller or the snapshot
gets the listing. The read of the open issues also gives the sub-issue counts of each open parent at
that time, and a change of a sub-issue after it moves them. A closed issue that left stays until the
next full read. When GitHub answers a read of its number with no issue of the repository, the store
tells the listing (`IncrementalListing.drop`), and the later reads of that listing leave the record
out (#7331).

The lanes of one process share one parsed snapshot of each repository (#8211). The process holds
the last snapshot that a listing loaded or kept, by the name of the repository, with one lock for
each repository. A read holds that lock for the load, the merge and the keep, and starts from the
held snapshot. It loads from its store only when the process holds none. When the listing is the
held one, it writes no file and only renews the shared copy (`SharedRefresh`), so the shared tier
keeps its check of the visibility at each round. Else it holds the new snapshot and saves it
through the store of its lane. Without this, each of the 17 lanes of a repository parsed and wrote the whole listing
for itself, and the memory that each lane thread freed stayed in its malloc arena until the kernel
killed the Service at its limit.

`SnapshotStore` is the seam of the place that keeps the snapshots. `FileSnapshotStore` keeps them
in the state directory of the roadmap, under the data directory: `listing` for `devops roadmap
intake`, and on the volume that their pods mount `listing-sweep` for `devops roadmap sweep` and
`listing-metrics` for `devops roadmap metrics` (`lane_listing`, #4854, #11118). So each file has one
writer: a sweep reads and writes the file of a repository only under the sweep lock of that
repository, and the schedule of the metrics job forbids two runs at one time. `intake_listing` and
`lane_listing` put the local file under a `TieredSnapshotStore` (`listing_shared`, #4668), which
shares one copy of each public repository through the cache Valkey: a cold process starts from the
newest copy, and the newest watermark wins. While Valkey fails, the local file is the only tier.

The project review reads a snapshot of the listing too, and keeps its own one under
`review-listing` (`review_listing`, #6603): the review reads the gap after its watermark and writes
no snapshot of intake, so each file has one writer (#4854). `snapshot_of` builds the snapshot of a
listing for either reader.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from devops_cli.config.defaults import (
    DEFAULT_ROADMAP_INTAKE_SNAPSHOT_MAX_AGE_HOURS,
    DEFAULT_ROADMAP_INTAKE_SNAPSHOT_OVERLAP_SECONDS,
)
from devops_cli.core.paths import validate_no_path_traversal
from devops_cli.lang import MESSAGES
from devops_cli.output.file_writer import write_bytes_file
from devops_cli.roadmap.stores.store import GitHubState, IssueRecord

logger = logging.getLogger(__name__)

# The query of the whole listing: every issue and pull request, open and closed.
FULL_LISTING: Final = "state=all"
# The query of every open issue and pull request.
OPEN_LISTING: Final = "state=open"
# The query of the issues and pull requests changed at or after `since`, the newest change first.
CHANGED_LISTING: Final = f"{FULL_LISTING}&sort=updated&direction=desc&since={{since}}"

# The directory of the snapshots in the state directory of the roadmap.
_SNAPSHOT_DIRNAME: Final = "listing"
# The directory of the review's own snapshot, apart from the one of intake and from the
# `listing-<lane>` directory of each lane of the Service.
_REVIEW_DIRNAME: Final = "review-listing"

# The key of the schema of the records that a snapshot holds: the first 16 hex characters of the
# sha256 of the JSON schema of `IssueRecord`. A snapshot with another key is read again in full.
LISTING_SCHEMA_KEY: Final = hashlib.sha256(
    json.dumps(IssueRecord.model_json_schema(), sort_keys=True).encode()
).hexdigest()[:16]

_MAX_AGE: Final = timedelta(hours=DEFAULT_ROADMAP_INTAKE_SNAPSHOT_MAX_AGE_HOURS)
_OVERLAP: Final = timedelta(seconds=DEFAULT_ROADMAP_INTAKE_SNAPSHOT_OVERLAP_SECONDS)


def changed_listing(since: datetime) -> str:
    """The query of the issues and pull requests that changed at or after `since`, the newest
    change first. GitHub gives the place of the next page as the time and the id of the last entry
    of a page, so an issue that leaves a page moves no other issue out of the read. An issue that
    changes during the read moves to the first page, which the read has; it is read on the next
    run."""
    return CHANGED_LISTING.format(since=since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))


class ListingSnapshot(BaseModel):
    """The issue listing of `repo` as a run read it: each issue's parsed record, the key of the
    schema of the records, the time of the last full read, and the watermark that the next run
    reads the changes from."""

    model_config = ConfigDict(frozen=True)

    repo: str
    schema_key: str
    full_at: datetime
    watermark: datetime
    issues: tuple[IssueRecord, ...]


_SNAPSHOT_JSON: Final = TypeAdapter(ListingSnapshot)


class SnapshotStore(Protocol):
    """The place that keeps one snapshot for each repository."""

    def load(self, repo: str) -> ListingSnapshot | None:
        """The snapshot of `repo`, or None when none is kept or it cannot be read."""
        ...

    def save(self, snapshot: ListingSnapshot) -> None:
        """Keep `snapshot` in place of the earlier one of its repository. A snapshot that cannot
        be kept is reported, and the earlier one stays."""
        ...


@runtime_checkable
class SharedRefresh(Protocol):
    """A store with a shared tier (`TieredSnapshotStore`). A read that changed nothing writes no
    file, but it calls `refresh`, so the shared tier still checks the visibility of the repository
    and renews its copy at each round, as it did at each save (#6611)."""

    def refresh(self, snapshot: ListingSnapshot) -> None:
        """Check the visibility of the repository of `snapshot` and renew its shared copy. Write
        no local file."""
        ...


@dataclass(frozen=True)
class FileSnapshotStore:
    """One JSON file for each repository, `<root>/<owner>/<name>.json`."""

    root: Path

    def path(self, repo: str) -> Path:
        """The file of `repo`; a name that climbs out of `root` raises `SecurityError`."""
        owner, _, name = (
            validate_no_path_traversal(repo, label="Repository").as_posix().partition("/")
        )
        return self.root / owner / f"{name}.json"

    def load(self, repo: str) -> ListingSnapshot | None:
        path = self.path(repo)
        try:
            text = path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            _report(MESSAGES.roadmap.intake_snapshot_unreadable, path, exc)
            return None
        try:
            return ListingSnapshot.model_validate_json(text)
        except ValidationError as exc:
            _report(MESSAGES.roadmap.intake_snapshot_unreadable, path, exc)
            return None

    def save(self, snapshot: ListingSnapshot) -> None:
        """Write the file through a temporary file and a rename in its directory, so a failed
        write leaves the earlier file whole."""
        path = self.path(snapshot.repo)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            write_bytes_file(path, _SNAPSHOT_JSON.dump_json(snapshot), atomic=True)
        except OSError as exc:
            _report(MESSAGES.roadmap.intake_snapshot_unsaved, path, exc)


def _report(message: str, path: Path, error: Exception) -> None:
    """Log `message` as a warning, with `path` and the first line of `error`."""
    reason = str(error).splitlines()[0][:200] if str(error) else type(error).__name__
    logger.warning(message.format(path=path, reason=reason))


def _state_dir(state_dir: Path | None) -> Path:
    """`state_dir`, or the state directory of the roadmap, which is `roadmap` under the data
    directory where a review keeps its data (`core.repo.resolve_review_data_path`). A project
    review reads the snapshot that intake writes, so the two commands must find one directory,
    inside a review and out (#9976)."""
    if state_dir is not None:
        return state_dir
    from devops_cli.config.settings import load_settings
    from devops_cli.core.repo import resolve_review_data_path
    from devops_cli.roadmap.run import service_state_dir

    return service_state_dir(resolve_review_data_path(load_settings().data.dir))


def snapshot_root(state_dir: Path | None = None) -> Path:
    """Where the snapshots are kept: `listing` in `state_dir`, the state directory of the
    roadmap, which is `roadmap` under the data directory when it is None."""
    return _state_dir(state_dir) / _SNAPSHOT_DIRNAME


def review_listing(state_dir: Path | None = None) -> FileSnapshotStore:
    """Where the project review keeps its own snapshot of the listing (#6603): `review-listing` in
    `state_dir`, the state directory of the roadmap, apart from the snapshot of intake and from the
    directory `listing-<lane>` of each lane of the Service, so each file has one writer (#4854)."""
    return FileSnapshotStore(_state_dir(state_dir) / _REVIEW_DIRNAME)


class ListingRead(Protocol):
    """How a store reads the issues and pull requests of a repository, by number:
    `IncrementalListing`, or the read-only listing of the project review (#4692). `read_issues`
    reads the listing of a query and parses each issue it gets."""

    def read(
        self, repo: str, read_issues: Callable[[str], list[IssueRecord]]
    ) -> dict[int, IssueRecord]: ...

    def drop(self, repo: str, number: int) -> None:
        """Keep the record of number `number` out of the later reads of `repo`: GitHub answered
        a read of that number with no issue of the repository (#7331)."""
        ...


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass
class _Held:
    """The snapshot of one repository that the process holds, and the lock of its reads."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    snapshot: ListingSnapshot | None = None


# The held snapshot of each repository of the process, by the casefolded name (the `key` of
# `RepoRef`). A holder is made once for a name and stays, so the lock of a repository is stable.
_HELD: Final[dict[str, _Held]] = {}
_HELD_GUARD: Final = threading.Lock()


def _holder(repo: str) -> _Held:
    """The holder of `repo`, made at its first read."""
    with _HELD_GUARD:
        return _HELD.setdefault(repo.casefold(), _Held())


def reset_held_listings() -> None:
    """Drop the snapshot that the process holds for each repository, so the next read loads from
    its store: the state of a new process. A test that stands for a new process calls it."""
    with _HELD_GUARD:
        holders = list(_HELD.values())
    for holder in holders:
        with holder.lock:
            holder.snapshot = None


@dataclass(frozen=True)
class IncrementalListing:
    """How a store reads every issue of a repository: the snapshot that `snapshots` keeps and the
    open and the changed issues (`_changed`), or the whole listing when `full` or when no snapshot
    is fit to read from. Each read keeps a new snapshot, except one that changes nothing.

    The reads of one repository run one after the other, through the snapshot that the process
    holds for it (see the module text): the store is asked only when the process holds none, and
    gets a snapshot only when the listing changed.

    The incremental read does not show a closed issue that left the repository. So the listing
    keeps the numbers that `drop` names, for each repository, and leaves their records out of each
    later read and of the snapshot that the read keeps, whichever copy of the snapshot the read
    starts from. A number stays out until GitHub lists it as open or changed, or until the next
    full read, which gives only the issues that the repository holds (#7331)."""

    snapshots: SnapshotStore
    full: bool = False
    clock: Callable[[], datetime] = _now
    schema_key: str = LISTING_SCHEMA_KEY
    # The numbers that left each repository since the last full read, by the casefolded name.
    _left: dict[str, set[int]] = field(default_factory=dict, init=False, repr=False, compare=False)

    def read(
        self, repo: str, read_issues: Callable[[str], list[IssueRecord]]
    ) -> dict[int, IssueRecord]:
        """Every issue and pull request of `repo` by number, the newest first. `read_issues`
        reads the listing of a query and parses each issue it gets."""
        from devops_cli.core import clock as core_clock
        from devops_cli.roadmap.failure import StepName
        from devops_cli.roadmap.step_metrics import (
            current_step_lane,
            current_step_row,
            observe_step,
        )
        from devops_cli.telemetry.tracer import trace_span

        with (
            observe_step(repo, current_step_row(), StepName.LISTING, lane=current_step_lane()),
            trace_span("roadmap.listing read", {"repository": repo}) as span,
        ):
            started = self.clock()
            holder = _holder(repo)
            wait_started = core_clock.monotonic()
            with holder.lock:
                lock_wait_seconds = core_clock.monotonic() - wait_started
                held = None
                if not self.full:
                    if holder.snapshot is None:
                        holder.snapshot = self._fit(self.snapshots.load(repo), started)
                    held = self._fit(holder.snapshot, started)
                left = self._left.setdefault(repo.casefold(), set())
                if held is None:
                    mode = "full"
                    listed = {issue.number: issue for issue in read_issues(FULL_LISTING)}
                    full_at = started
                    left.clear()
                else:
                    mode = "incremental"
                    listed = self._changed(held, left, read_issues)
                    full_at = held.full_at
                self._keep(holder, repo, listed, full_at=full_at, started=started)
            span.set_attribute("mode", mode)
            span.set_attribute("issue_count", len(listed))
            span.set_attribute("lock_wait_seconds", lock_wait_seconds)
            from devops_cli.roadmap.stores.item_read_model import write_listing_read_model

            write_listing_read_model(repo, listed.values())
            return listed

    def drop(self, repo: str, number: int) -> None:
        """Keep the record of number `number` out of the later reads of `repo`, and so out of
        the snapshots that they keep: GitHub answered a read of that number with no issue of the
        repository."""
        self._left.setdefault(repo.casefold(), set()).add(number)

    @staticmethod
    def _changed(
        held: ListingSnapshot, left: set[int], read_issues: Callable[[str], list[IssueRecord]]
    ) -> dict[int, IssueRecord]:
        """The listing of `held` with the open issues and the issues changed since its watermark.

        The open issues are read first. An issue that closes, opens or reopens between the two
        reads is then in the read of the changes, whose record wins. An open issue of `held` that
        neither read gives left the repository, and its record goes out (#11118). If GitHub gave
        the close of an issue late, the next run reads it again, because its watermark is 60 s
        back. A failed page raises, and the snapshot stays as it was.

        The first merge gives the listing at the time of the open read, with the counts that this
        read gives. A changed issue that is closed and not in the open read closed before it, so
        those counts hold its close. The second merge moves the counts by the later changes."""
        opened = read_issues(OPEN_LISTING)
        changed = read_issues(changed_listing(held.watermark))
        open_numbers = {issue.number for issue in opened}
        fresh = open_numbers | {issue.number for issue in changed}
        left.difference_update(fresh)
        kept = [
            issue
            for issue in held.issues
            if issue.number not in left
            and (issue.number in fresh or issue.state is not GitHubState.OPEN)
        ]
        closed_before = [
            issue
            for issue in changed
            if issue.number not in open_numbers and issue.state is GitHubState.CLOSED
        ]
        at_open_read = merged(kept, [*opened, *closed_before])
        return merged(list(at_open_read.values()), changed)

    def _fit(self, held: ListingSnapshot | None, now: datetime) -> ListingSnapshot | None:
        """`held` when a run can read the changes from it: its records have this schema, and its
        last full read is younger than the max age."""
        if held is None or held.schema_key != self.schema_key or now - held.full_at >= _MAX_AGE:
            return None
        return held

    def _keep(
        self,
        holder: _Held,
        repo: str,
        listed: dict[int, IssueRecord],
        *,
        full_at: datetime,
        started: datetime,
    ) -> None:
        """Hold the listing as the new snapshot, see `snapshot_of`, and save it through the store.
        The caller holds the lock of `holder`. A listing that is the held snapshot is not saved:
        its store only renews its shared copy, if it has one. A save that failed (the store
        reports it and goes on) is not tried again until the listing changes, so the file of a
        lane can stay older than the held snapshot; a restart reads the gap after its watermark."""
        snapshot = snapshot_of(
            repo, listed, schema_key=self.schema_key, full_at=full_at, started=started
        )
        if snapshot == holder.snapshot:
            if isinstance(self.snapshots, SharedRefresh):
                self.snapshots.refresh(snapshot)
            return
        holder.snapshot = snapshot
        self.snapshots.save(snapshot)


def snapshot_of(
    repo: str,
    listed: Mapping[int, IssueRecord],
    *,
    schema_key: str,
    full_at: datetime,
    started: datetime,
) -> ListingSnapshot:
    """The snapshot of the listing `listed`: its records, the key of their schema, the time of the
    last full read, and a watermark that is the earlier of the start of the read and GitHub's newest
    change, less the overlap, so a local clock ahead of GitHub's skips no change."""
    changes = [issue.updated_at for issue in listed.values() if issue.updated_at is not None]
    newest = min(started, max(changes)) if changes else started
    return ListingSnapshot(
        repo=repo,
        schema_key=schema_key,
        full_at=full_at,
        watermark=newest - _OVERLAP,
        issues=tuple(listed.values()),
    )


def intake_listing(state_dir: Path | None = None, *, full: bool = False) -> IncrementalListing:
    """How intake reads every issue: the snapshot that `state_dir` keeps, see `snapshot_root`, the
    open issues and the issues changed since its watermark, or the whole listing on `full`.
    `devops roadmap intake` reads through it (#4448, #3670). The local file sits under the shared
    tier (#4668)."""
    return IncrementalListing(_tiered(FileSnapshotStore(snapshot_root(state_dir))), full=full)


def lane_listing(state_dir: Path, lane: str) -> IncrementalListing:
    """How the runs of the job `lane`, `sweep` or `metrics`, read every issue: the snapshot that
    `state_dir` keeps for the job in `listing-<lane>`, apart from the one of intake, the open issues
    and the issues changed since its watermark. One run at a time writes each file of the job
    (#4854, #11118). The jobs of a repository share one copy in the shared tier, where the newest
    watermark wins (#4668)."""
    return IncrementalListing(_tiered(FileSnapshotStore(state_dir / f"{_SNAPSHOT_DIRNAME}-{lane}")))


def _tiered(local: SnapshotStore) -> SnapshotStore:
    """`local` under the shared tier of the process (#4668). The import is local, since the
    shared store reads the types of this module."""
    from devops_cli.roadmap.stores.listing_shared import TieredSnapshotStore

    return TieredSnapshotStore(local)


def lane_snapshot_dirs(state_dir: Path) -> dict[str, Path]:
    """The snapshot directory `listing-<lane>` of each lane that `state_dir` holds, by the name of
    the lane (#5553). The snapshot of intake, `listing`, is not one of them."""
    prefix = f"{_SNAPSHOT_DIRNAME}-"
    if not state_dir.is_dir():
        return {}
    return {
        path.name.removeprefix(prefix): path
        for path in state_dir.iterdir()
        if path.is_dir() and path.name.startswith(prefix)
    }


def _parent_deltas(
    listed: Mapping[int, IssueRecord],
    fresh: Mapping[int, IssueRecord],
) -> dict[int, tuple[int, int]]:
    """Return `(total_delta, completed_delta)` for held parents absent from `fresh`."""
    deltas: dict[int, list[int]] = {}
    for number, issue in fresh.items():
        for record, sign in ((listed.get(number), -1), (issue, 1)):
            if record is None or record.parent is None or record.parent in fresh:
                continue
            pair = deltas.setdefault(record.parent, [0, 0])
            pair[0] += sign
            pair[1] += sign if record.state == GitHubState.CLOSED else 0
    return {
        parent: (total, completed)
        for parent, (total, completed) in deltas.items()
        if (total or completed) and parent in listed
    }


def merged(held: Sequence[IssueRecord], changed: Sequence[IssueRecord]) -> dict[int, IssueRecord]:
    """The issues of `held` with each issue of `changed` in place of its record, the highest
    number first, as the full listing gives them.

    GitHub does not move the `updated_at` of a parent when a sub-issue joins, leaves, closes, or
    reopens. Each changed sub-issue therefore moves the total and completed counts of each parent
    that `changed` does not hold, using only the held and changed records."""
    listed = {issue.number: issue for issue in held}
    fresh = {issue.number: issue for issue in changed}
    deltas = _parent_deltas(listed, fresh)
    listed |= fresh
    for parent, (d_total, d_completed) in deltas.items():
        kept = listed[parent]
        total = max(kept.sub_issues + d_total, 0)
        completed = max(min(kept.sub_issues_completed + d_completed, total), 0)
        listed[parent] = kept.model_copy(
            update={"sub_issues": total, "sub_issues_completed": completed}
        )
    return dict(sorted(listed.items(), reverse=True))


__all__ = [
    "CHANGED_LISTING",
    "FULL_LISTING",
    "LISTING_SCHEMA_KEY",
    "OPEN_LISTING",
    "FileSnapshotStore",
    "IncrementalListing",
    "ListingSnapshot",
    "SnapshotStore",
    "changed_listing",
    "intake_listing",
    "lane_listing",
    "lane_snapshot_dirs",
    "merged",
    "reset_held_listings",
    "review_listing",
    "snapshot_of",
    "snapshot_root",
]
