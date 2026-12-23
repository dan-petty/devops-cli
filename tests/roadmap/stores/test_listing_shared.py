"""The listing snapshot shared through the cache Valkey, over the local file of each process (#4668).

Each test reads the listing through `IncrementalListing` and a `GitHubRoadmapStore` on the GitHub
API fake, with a `TieredSnapshotStore` over a local directory and the in-memory Valkey of
`shared_valkey`. A new process is a new `TieredSnapshotStore` after `reset_shared_snapshots`,
which drops the state of the shared store and the visibility answers of the process. The counters
are read on the OTLP fake.
"""

from __future__ import annotations

import hashlib
import json
import threading
import zlib
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.config.defaults import DEFAULT_BRAIN_SNAPSHOT_LOAD_MAX_BYTES
from devops_cli.github.session import get_github_session
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
from devops_cli.roadmap.stores.listing_snapshot import (
    LISTING_SCHEMA_KEY,
    FileSnapshotStore,
    IncrementalListing,
    ListingSnapshot,
)
from devops_cli.roadmap.stores.store import IssueRecord
from devops_cli.valkey.cache import ValkeyCacheTier
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.valkey import valkey_client_on
from tests.support.gh_process import fresh_quota
from tests.support.roadmap_github_store import REPO, RecordedGh, issue_payload
from tests.support.waits import THREAD_HANDOFF_BOUND_SECONDS

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.listing_shared import (
        TieredSnapshotStore,
        ValkeySnapshotStore,
    )
    from devops_cli.roadmap.stores.visibility import Visibility

STARTED = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
REPOSITORY_URL = f"https://api.github.com/repos/{REPO}"
FULL = f"/repos/{REPO}/issues?state=all&per_page=100"
OPEN = f"/repos/{REPO}/issues?state=open&per_page=100"
SNAPSHOT_KEY = f"valkey:roadmap:v1:snapshot:{REPO}"


def _since(at: str) -> str:
    """The path of the read of the issues changed since `at`, newest change first."""
    return f"/repos/{REPO}/issues?state=all&sort=updated&direction=desc&since={at}&per_page=100"


def _issue(number: int, *, updated: str = "2026-01-01T09:00:00Z", **changes: Any) -> Any:
    """Issue `number` as the listing gives it, last changed at `updated`."""
    return issue_payload(
        number, updated_at=updated, repository_url=REPOSITORY_URL, body="Text", **changes
    )


def _public(repo: str) -> Visibility:
    from devops_cli.roadmap.stores.visibility import Visibility

    return Visibility.PUBLIC


def _private(repo: str) -> Visibility:
    from devops_cli.roadmap.stores.visibility import Visibility

    return Visibility.PRIVATE


def _tiered(
    root: Path,
    *,
    at: datetime = STARTED,
    visibility: Callable[[str], Visibility] = _public,
    shared: Callable[[], ValkeySnapshotStore | None] | None = None,
    user: str | None = None,
) -> TieredSnapshotStore:
    """The tiered store of a process at `at`, over the local directory `root`.

    `user` gives the ACL user that the process sends; with none, the store reads
    `valkey.username`, which the test config leaves empty.

    The import is local, so the module loads on a base without the store.
    """
    from devops_cli.roadmap.stores.listing_shared import TieredSnapshotStore, shared_snapshot_store

    sent = {} if user is None else {"user": lambda: user}
    return TieredSnapshotStore(
        FileSnapshotStore(root),
        shared=shared or shared_snapshot_store,
        visibility=visibility,
        clock=lambda: at,
        **sent,
    )


def _round(
    tiered: TieredSnapshotStore, *, at: datetime = STARTED, full: bool = False
) -> list[IssueRecord]:
    """One listing round at `at` through `tiered`: every issue, the newest first."""
    listing = IncrementalListing(tiered, full=full, clock=lambda: at)
    store = GitHubRoadmapStore(
        REPO, runner=RecordedGh({}), session=get_github_session(), listing=listing
    )
    return list(store.issues())


def _new_process() -> None:
    """Drop what a process keeps between rounds: the shared store and the held snapshots."""
    from devops_cli.roadmap.stores.listing_shared import reset_shared_snapshots
    from devops_cli.roadmap.stores.listing_snapshot import reset_held_listings

    reset_shared_snapshots()
    reset_held_listings()


def _valkey_store(tier: ValkeyCacheTier) -> ValkeySnapshotStore:
    from devops_cli.roadmap.stores.listing_shared import ValkeySnapshotStore

    return ValkeySnapshotStore(tier)


def _snapshot(watermark: datetime, *numbers: int, full_at: datetime = STARTED) -> ListingSnapshot:
    """A snapshot of the issues `numbers`, read in full at `full_at`, with `watermark`."""
    records = tuple(
        IssueRecord(
            number=number,
            title=f"Issue {number}",
            url=f"https://github.com/{REPO}/issues/{number}",
            body="Text",
            updated_at=STARTED - timedelta(hours=1),
        )
        for number in numbers
    )
    return ListingSnapshot(
        repo=REPO,
        schema_key=LISTING_SCHEMA_KEY,
        full_at=full_at,
        watermark=watermark,
        issues=records,
    )


def _shared(server: FakeServer) -> tuple[str | None, list[str]]:
    """The watermark of the shared snapshot and the numbers of its issues, the highest first."""
    reader = FakeValkey(server=server, decode_responses=True)
    meta = reader.hget(SNAPSHOT_KEY, "meta")
    numbers = sorted((f for f in reader.hkeys(SNAPSHOT_KEY) if f != "meta"), key=int, reverse=True)
    return (None if meta is None else json.loads(meta)["watermark"]), numbers


def _keys(server: FakeServer) -> list[str]:
    return sorted(FakeValkey(server=server, decode_responses=True).keys("*"))


def _queries(github_api: GitHubApiFake) -> list[dict[str, str]]:
    return [dict(request.url.params) for request in github_api.sent]


def _summed(otlp: FakeCollector, name: str, *labels: str) -> dict[tuple[str, ...], float]:
    counted: dict[tuple[str, ...], float] = {}
    for attributes, value in otlp.points(name):
        point = tuple(attributes[label] for label in labels)
        counted[point] = counted.get(point, 0) + value
    return counted


def _reads(otlp: FakeCollector) -> dict[tuple[str, ...], float]:
    from devops_cli.telemetry.instruments import BRAIN_READS_TOTAL

    return _summed(otlp, BRAIN_READS_TOTAL.name, "store", "result")


def _writes(otlp: FakeCollector) -> dict[tuple[str, ...], float]:
    from devops_cli.telemetry.instruments import BRAIN_WRITES_TOTAL

    return _summed(otlp, BRAIN_WRITES_TOTAL.name, "store", "result")


def _errors(otlp: FakeCollector) -> dict[tuple[str, ...], float]:
    from devops_cli.telemetry.instruments import VALKEY_CACHE_ERRORS_TOTAL

    return _summed(otlp, VALKEY_CACHE_ERRORS_TOTAL.name, "op", "error")


def _saved(otlp: FakeCollector) -> dict[tuple[str, ...], float]:
    from devops_cli.telemetry.instruments import BRAIN_GITHUB_REQUESTS_SAVED_TOTAL

    return _summed(otlp, BRAIN_GITHUB_REQUESTS_SAVED_TOTAL.name, "store")


def _labels_with_a_name(otlp: FakeCollector) -> list[str]:
    """Each label value of the brain counters that names the repository or holds a number."""
    from devops_cli.telemetry.instruments import (
        BRAIN_GITHUB_REQUESTS_SAVED_TOTAL,
        BRAIN_READS_TOTAL,
        BRAIN_WRITES_TOTAL,
        VALKEY_CACHE_ERRORS_TOTAL,
    )

    names = (
        BRAIN_READS_TOTAL,
        BRAIN_WRITES_TOTAL,
        VALKEY_CACHE_ERRORS_TOTAL,
        BRAIN_GITHUB_REQUESTS_SAVED_TOTAL,
    )
    return [
        f"{label}={value}"
        for name in names
        for attributes, _ in otlp.points(name.name)
        for label, value in attributes.items()
        if label not in {"store", "result", "op", "error"}
        or "/" in value
        or any(character.isdigit() for character in value)
    ]


@pytest.mark.usefixtures("shared_valkey")
def test_a_cold_process_reads_the_shared_snapshot_and_at_most_two_pages(
    github_api: GitHubApiFake, tmp_path: Path, otlp: FakeCollector
) -> None:
    """A process with no local snapshot starts from the shared one, reads one page of open
    issues and one of changes, and counts the 3 pages of the full read that it did not send."""
    closed = [_issue(n, state="closed") for n in range(250, 3, -1)]
    github_api.route("GET", FULL, github_json([*closed, _issue(3), _issue(2), _issue(1)]))
    _round(_tiered(tmp_path / "first"))
    _new_process()
    github_api.sent.clear()
    otlp.clear()
    changed = [_issue(n, updated="2026-01-01T10:30:00Z", title=f"new title {n}") for n in (3, 2, 1)]
    github_api.route("GET", OPEN, github_json(changed))
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json(changed))
    later = STARTED + timedelta(hours=1)

    issues = _round(_tiered(tmp_path / "cold", at=later), at=later)

    kept = FileSnapshotStore(tmp_path / "cold").load(REPO)
    titles = {issue.number: issue.title for issue in issues}
    assert (
        [query.get("since") for query in _queries(github_api)],
        len(issues),
        [titles[n] for n in (1, 2, 3)],
        None if kept is None else len(kept.issues),
        _saved(otlp),
        _reads(otlp),
        _labels_with_a_name(otlp),
    ) == (
        [None, "2026-01-01T08:59:00Z"],
        250,
        ["new title 1", "new title 2", "new title 3"],
        250,
        {("snapshot",): 3.0},
        {("snapshot", "shared"): 1.0},
        [],
    )


def test_the_newer_copy_of_the_two_tiers_gives_the_watermark(
    github_api: GitHubApiFake, tmp_path: Path, shared_valkey: ValkeyCacheTier
) -> None:
    """The local copy has the watermark 09:00 and the shared copy 10:00: the read starts at 10:00."""
    FileSnapshotStore(tmp_path).save(_snapshot(STARTED - timedelta(hours=1), 2, 1))
    _valkey_store(shared_valkey).save(_snapshot(STARTED, 3, 2, 1))
    github_api.route("GET", OPEN, github_json([_issue(3), _issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T10:00:00Z"), github_json([]))
    later = STARTED + timedelta(hours=1)

    numbers = [issue.number for issue in _round(_tiered(tmp_path, at=later), at=later)]

    assert ([query.get("since") for query in _queries(github_api)], numbers) == (
        [None, "2026-01-01T10:00:00Z"],
        [3, 2, 1],
    )


def test_a_round_with_the_shared_tier_down_reads_the_local_file(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    otlp: FakeCollector,
) -> None:
    """T2: the round reads the changes since the local watermark and keeps the new local file;
    one command reaches Valkey, and the round reads no visibility."""
    FileSnapshotStore(tmp_path).save(_snapshot(STARTED - timedelta(minutes=1), 2, 1))
    new = _issue(3, updated="2026-01-01T10:30:00Z")
    github_api.route("GET", OPEN, github_json([new, _issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T09:59:00Z"), github_json([new]))
    asked: list[str] = []

    def visibility(repo: str) -> Visibility:
        asked.append(repo)
        return _public(repo)

    valkey_server.connected = False
    later = STARTED + timedelta(hours=1)
    numbers = [
        i.number for i in _round(_tiered(tmp_path, at=later, visibility=visibility), at=later)
    ]
    kept = FileSnapshotStore(tmp_path).load(REPO)

    assert (
        numbers,
        None if kept is None else [i.number for i in kept.issues],
        asked,
        _reads(otlp),
        _writes(otlp),
        _errors(otlp),
    ) == (
        [3, 2, 1],
        [3, 2, 1],
        [],
        {("snapshot", "fallback"): 1.0},
        {("snapshot", "skipped"): 1.0},
        {("hget", "connection"): 1.0, ("hget", "open"): 1.0},
    )


def test_a_trial_after_the_cooldown_lets_the_newer_snapshot_replace_the_older(
    tmp_path: Path,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    clock: ClockFake,
) -> None:
    """T4: the breaker is open; after the cooldown the save is the trial, which closes it, and
    the snapshot of watermark 10:00 replaces the one of 09:00."""
    from devops_cli.config.defaults import DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS

    _valkey_store(shared_valkey).save(_snapshot(STARTED - timedelta(hours=1), 1))
    valkey_server.connected = False
    tiered = _tiered(tmp_path)
    tiered.load(REPO)
    valkey_server.connected = True
    in_the_cooldown = (shared_valkey.is_open, _shared(valkey_server)[0])
    clock.shift(DEFAULT_VALKEY_CACHE_BREAKER_COOLDOWN_SECONDS)

    tiered.save(_snapshot(STARTED, 2, 1))

    assert (in_the_cooldown, shared_valkey.is_open, _shared(valkey_server)) == (
        (True, "2026-01-01T09:00:00Z"),
        False,
        ("2026-01-01T10:00:00Z", ["2", "1"]),
    )


def _between_watch_and_exec(action: Callable[[], None]) -> Callable[[tuple[Any, ...]], None]:
    """An `after_command` hook of the fake that runs `action` once, after the read of the first
    WATCH transaction and before its EXEC."""
    watched: list[tuple[Any, ...]] = []

    def hook(command: tuple[Any, ...]) -> None:
        if command[0] == "WATCH":
            watched.append(command)
        elif command[0] == "HGET" and len(watched) == 1:
            watched.append(command)
            action()

    return hook


def test_an_older_writer_loses_its_watch_transaction(
    tmp_path: Path, valkey_server: FakeServer, shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """T4: a writer of watermark 10:15 reads the shared watermark 10:00, and another client
    writes 10:30 before its EXEC. Its transaction writes nothing, it does not try again, and it
    leaves no temporary key."""
    _valkey_store(shared_valkey).save(_snapshot(STARTED, 1))
    other = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    racing = ValkeyCacheTier(
        valkey_client_on(
            valkey_server,
            after_command=_between_watch_and_exec(
                lambda: other.save(_snapshot(STARTED + timedelta(minutes=30), 3, 1))
            ),
        )
    )
    otlp.clear()

    _tiered(tmp_path, shared=lambda: _valkey_store(racing)).save(
        _snapshot(STARTED + timedelta(minutes=15), 2, 1)
    )

    assert (_shared(valkey_server), _keys(valkey_server), _writes(otlp)) == (
        ("2026-01-01T10:30:00Z", ["3", "1"]),
        [SNAPSHOT_KEY],
        {("snapshot", "older"): 1.0, ("snapshot", "shared"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
def test_an_older_watermark_does_not_replace_the_shared_snapshot(
    tmp_path: Path, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """The shared snapshot of 10:00 keeps its watermark and records; the local file takes 09:00."""
    _tiered(tmp_path / "newer").save(_snapshot(STARTED, 2, 1))
    otlp.clear()

    _tiered(tmp_path / "older").save(_snapshot(STARTED - timedelta(hours=1), 1))

    kept = FileSnapshotStore(tmp_path / "older").load(REPO)
    assert (
        _shared(valkey_server),
        None if kept is None else kept.watermark,
        _writes(otlp),
    ) == (
        ("2026-01-01T10:00:00Z", ["2", "1"]),
        STARTED - timedelta(hours=1),
        {("snapshot", "older"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
def test_a_full_read_replaces_the_shared_snapshot_whole(
    github_api: GitHubApiFake, tmp_path: Path, valkey_server: FakeServer
) -> None:
    """Issue 2 left the repository: the full read lists 1 and 3, and the shared snapshot holds
    only them, with no temporary key left."""
    github_api.route("GET", FULL, github_json([_issue(3), _issue(2), _issue(1)]))
    _round(_tiered(tmp_path))
    github_api.route(
        "GET", FULL, github_json([_issue(3, updated="2026-01-01T09:30:00Z"), _issue(1)])
    )
    later = STARTED + timedelta(hours=1)

    _round(_tiered(tmp_path, at=later), at=later, full=True)

    assert (_shared(valkey_server), _keys(valkey_server)) == (
        ("2026-01-01T09:29:00Z", ["3", "1"]),
        [SNAPSHOT_KEY],
    )


@pytest.mark.usefixtures("shared_valkey")
def test_no_key_of_a_private_repository_is_written(
    github_api: GitHubApiFake, tmp_path: Path, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """A round for a private repository writes no key and uses no shared copy. The private
    answer is kept for the round, so GitHub gets one visibility read, and each counter counts
    `private` once."""
    from devops_cli.roadmap.stores.listing_shared import repository_visibility

    private = RecordedGh({"isPrivate": {"data": {"repository": {"isPrivate": True}}}})
    github_api.route("GET", FULL, github_json([_issue(2), _issue(1)]))

    _round(_tiered(tmp_path, visibility=lambda repo: repository_visibility(repo, runner=private)))

    assert (_keys(valkey_server), len(private.calls), _reads(otlp), _writes(otlp)) == (
        [],
        1,
        {("snapshot", "private"): 1.0},
        {("snapshot", "private"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
def test_a_private_repository_is_shared_only_under_the_sweep_user(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A round of a private repository writes its shared copy while the process sends the `sweep`
    user, and a round of a new process that sends no user removes the copy and uses none."""
    from devops_cli.config.settings import reset_settings_cache
    from devops_cli.roadmap.stores.visibility import SWEEP_USER

    github_api.route("GET", FULL, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", OPEN, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json([]))
    monkeypatch.setenv("DEVOPS_CLI_VALKEY_USER", SWEEP_USER)
    reset_settings_cache()

    _round(_tiered(tmp_path, visibility=_private))
    swept = _shared(valkey_server)

    _new_process()
    monkeypatch.delenv("DEVOPS_CLI_VALKEY_USER")
    reset_settings_cache()
    later = STARTED + timedelta(hours=1)
    _round(_tiered(tmp_path, at=later, visibility=_private), at=later)

    assert (swept, _keys(valkey_server)) == (("2026-01-01T08:59:00Z", ["2", "1"]), [])


@pytest.mark.usefixtures("shared_valkey")
def test_a_private_repository_writes_no_shared_key_and_reads_github_under_agent_user(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Under the `agent` ACL user (#6589), a round of a private repository writes no shared key
    and reads GitHub rather than hitting any shared copy."""
    from devops_cli.config.settings import reset_settings_cache

    github_api.route("GET", FULL, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", OPEN, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json([]))
    monkeypatch.setenv("DEVOPS_CLI_VALKEY_USER", "agent")
    reset_settings_cache()

    records = _round(_tiered(tmp_path, visibility=_private))

    assert (
        [r.number for r in records],
        _keys(valkey_server),
        len(github_api.sent),
        _reads(otlp),
        _writes(otlp),
    ) == (
        [2, 1],
        [],
        1,
        {("snapshot", "private"): 1.0},
        {("snapshot", "private"): 1.0},
    )


def _round_after_a_failed_visibility_read(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    clock: ClockFake,
    *,
    age: timedelta,
    error: str = "API rate limit exceeded",
    change: Callable[[FakeValkey], object] = lambda client: None,
) -> tuple[set[str], int]:
    """A round of a public repository writes its shared copy, and `change` changes the Valkey of
    the copy. Then a round in a new process `age` later finds that its visibility read fails with
    `error`. The result is the commands that the second round sent alone for the key (and its
    temporary keys), and the count of its visibility reads. A command of a pipeline is not sent
    alone, and a script names its key after the script and the count of keys. The `clock`
    fixture moves the TTL of the key with the round, and the quota of the rate limiter is fresh
    again after the move."""
    from devops_cli.roadmap.stores.listing_shared import repository_visibility

    github_api.route("GET", FULL, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", OPEN, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json([]))
    _round(_tiered(tmp_path))
    change(FakeValkey(server=valkey_server))
    _new_process()
    otlp.clear()
    sent: set[str] = set()

    def record(command: tuple[Any, ...]) -> None:
        key = command[3] if command[0] == "EVAL" else command[1] if len(command) > 1 else ""
        if str(key).startswith(SNAPSHOT_KEY):
            sent.add(command[0])

    store = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server, after_command=record)))
    failing = RecordedGh({"isPrivate": (1, error)})
    clock.shift(age)
    fresh_quota()
    later = STARTED + age

    _round(
        _tiered(
            tmp_path,
            at=later,
            shared=lambda: store,
            visibility=lambda repo: repository_visibility(repo, runner=failing),
        ),
        at=later,
    )
    return sent, len(failing.calls)


@pytest.mark.usefixtures("shared_valkey")
def test_a_failed_visibility_read_leaves_a_shared_copy_saved_in_the_last_half_hour(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    clock: ClockFake,
) -> None:
    """A round of a public repository writes its shared copy. 20 min later, in a new process,
    the visibility read fails with the quota error of GitHub. The last save is younger than
    30 min, so the round keeps the shared copy as it is. It reads `meta` and the TTL of the key
    in one pipeline and sends no command alone for the key, reads the visibility once and counts
    `unknown` on each counter."""
    saved: list[dict[bytes, bytes]] = []

    sent, reads = _round_after_a_failed_visibility_read(
        github_api,
        tmp_path,
        valkey_server,
        otlp,
        clock,
        age=timedelta(minutes=20),
        change=lambda client: saved.append(client.hgetall(SNAPSHOT_KEY)),
    )

    assert (
        [FakeValkey(server=valkey_server).hgetall(SNAPSHOT_KEY)] == saved,
        sorted(saved[0]),
        sent,
        reads,
        _reads(otlp),
        _writes(otlp),
    ) == (
        True,
        [b"1", b"2", b"meta"],
        set(),
        1,
        {("snapshot", "unknown"): 1.0},
        {("snapshot", "unknown"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
def test_a_failed_visibility_read_removes_a_shared_copy_saved_more_than_half_an_hour_ago(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    clock: ClockFake,
) -> None:
    """A round of a public repository writes its shared copy. 31 min later, in a new process,
    the visibility read fails as for a token that cannot see the repository. A save comes only
    after a public answer, which a process keeps for at most 30 min, so no process saw the
    repository as public in the last hour: the round removes the key with one script, uses no
    shared copy, and counts `removed`."""
    sent, reads = _round_after_a_failed_visibility_read(
        github_api,
        tmp_path,
        valkey_server,
        otlp,
        clock,
        age=timedelta(minutes=31),
        error=f"Could not resolve to a Repository with the name '{REPO}'.",
    )

    assert (_keys(valkey_server), sent, reads, _reads(otlp), _writes(otlp)) == (
        [],
        {"WATCH", "PTTL"},
        1,
        {("snapshot", "unknown"): 1.0},
        {("snapshot", "removed"): 1.0, ("snapshot", "unknown"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
@pytest.mark.parametrize(
    ("change", "keys"),
    [
        pytest.param(lambda client: client.delete(SNAPSHOT_KEY), [], id="no-key"),
        pytest.param(
            lambda client: client.persist(SNAPSHOT_KEY), [SNAPSHOT_KEY], id="key-with-no-ttl"
        ),
    ],
)
def test_a_failed_visibility_read_with_no_ttl_to_read_removes_nothing(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    otlp: FakeCollector,
    clock: ClockFake,
    change: Callable[[FakeValkey], object],
    keys: list[str],
) -> None:
    """The shared copy of a public repository goes, or its key loses its TTL. 31 min later, in
    a new process, the visibility read fails. The round has no age of a save to read, so it
    removes nothing: it sends no command alone for the key and counts `unknown` only."""
    sent, reads = _round_after_a_failed_visibility_read(
        github_api, tmp_path, valkey_server, otlp, clock, age=timedelta(minutes=31), change=change
    )

    assert (_keys(valkey_server), sent, reads, _reads(otlp), _writes(otlp)) == (
        keys,
        set(),
        1,
        {("snapshot", "unknown"): 1.0},
        {("snapshot", "unknown"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
def test_a_save_during_a_failed_visibility_read_keeps_the_shared_copy(
    tmp_path: Path, valkey_server: FakeServer, otlp: FakeCollector, clock: ClockFake
) -> None:
    """A process saves the shared copy of a public repository, and 61 min pass. A new process
    loads the repository, and while its visibility read fails, another process with a public
    answer saves the same records, which sets the TTL of the key again. The copy is fresh when
    the load would remove it, so the key stays: only the save counts a write."""
    from devops_cli.roadmap.stores.visibility import Visibility

    snapshot = _snapshot(STARTED, 2, 1)
    _tiered(tmp_path / "first").save(snapshot)
    clock.shift(timedelta(minutes=61))
    later = STARTED + timedelta(minutes=61)
    _new_process()
    writer = _tiered(tmp_path / "writer", at=later)

    def unknown_after_a_save(repo: str) -> Visibility:
        writer.save(snapshot)
        return Visibility.UNKNOWN

    otlp.clear()

    loaded = _tiered(tmp_path / "reader", at=later, visibility=unknown_after_a_save).load(REPO)

    assert (loaded, _keys(valkey_server), _reads(otlp), _writes(otlp)) == (
        None,
        [SNAPSHOT_KEY],
        {("snapshot", "unknown"): 1.0},
        {("snapshot", "unchanged"): 1.0},
    )


def test_a_public_answer_is_kept_for_half_an_hour(clock: ClockFake) -> None:
    """A public answer is kept for 30 min: a check after 29 min gives public with no new read,
    and a check after 31 min reads GitHub again and gives private. A save comes only with a
    public answer, and an unknown answer removes a copy older than 30 min, so the shared copy of
    a repository that became private goes at most 1 hour after the change, the bound that the
    owner accepted on 2026-11-21."""
    from devops_cli.roadmap.stores.listing_shared import repository_visibility
    from devops_cli.roadmap.stores.visibility import Visibility

    replies = iter(
        [
            {"data": {"repository": {"isPrivate": False}}},
            {"data": {"repository": {"isPrivate": True}}},
        ]
    )
    runner = RecordedGh({"isPrivate": lambda args: next(replies)})

    first = repository_visibility(REPO, runner=runner)
    clock.shift(timedelta(minutes=29))
    second = repository_visibility(REPO, runner=runner)
    clock.shift(timedelta(minutes=2))
    third = repository_visibility(REPO, runner=runner)

    assert ((first, second, third), len(runner.calls)) == (
        (Visibility.PUBLIC, Visibility.PUBLIC, Visibility.PRIVATE),
        2,
    )


def test_an_unknown_visibility_is_kept_for_the_failure_ttl(clock: ClockFake) -> None:
    """A failed visibility read is kept for 60 s: a check after 59 s gives unknown with no new
    read, and a check after 61 s reads GitHub again and gives public."""
    from devops_cli.roadmap.stores.listing_shared import repository_visibility
    from devops_cli.roadmap.stores.visibility import Visibility

    replies = iter([(1, "API rate limit exceeded"), {"data": {"repository": {"isPrivate": False}}}])
    runner = RecordedGh({"isPrivate": lambda args: next(replies)})

    first = repository_visibility(REPO, runner=runner)
    clock.shift(59)
    second = repository_visibility(REPO, runner=runner)
    clock.shift(2)
    third = repository_visibility(REPO, runner=runner)

    assert ((first, second, third), len(runner.calls)) == (
        (Visibility.UNKNOWN, Visibility.UNKNOWN, Visibility.PUBLIC),
        2,
    )


def test_no_visibility_read_without_the_shared_tier(
    github_api: GitHubApiFake,
    tmp_path: Path,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
) -> None:
    from devops_cli.roadmap.stores.listing_shared import repository_visibility

    runner = RecordedGh({})
    github_api.route("GET", FULL, github_json([_issue(1)]))
    valkey_server.connected = False

    _round(_tiered(tmp_path, visibility=lambda repo: repository_visibility(repo, runner=runner)))

    assert runner.calls == []


def test_a_shared_load_past_its_budget_falls_back(
    tmp_path: Path,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    clock: ClockFake,
    otlp: FakeCollector,
) -> None:
    """The load of a shared snapshot of 1,200 records stops after the second `HSCAN`, and the
    reader takes the local snapshot."""
    local = _snapshot(STARTED - timedelta(hours=1), 1)
    FileSnapshotStore(tmp_path).save(local)
    _valkey_store(shared_valkey).save(_snapshot(STARTED, *range(1200, 0, -1)))
    scans: list[tuple[Any, ...]] = []

    def slow(command: tuple[Any, ...]) -> None:
        if command[0] == "HSCAN":
            scans.append(command)
            if len(scans) == 2:
                clock.shift(21)

    slow_tier = ValkeyCacheTier(valkey_client_on(valkey_server, after_command=slow))
    otlp.clear()

    loaded = _tiered(tmp_path, shared=lambda: _valkey_store(slow_tier)).load(REPO)

    assert (loaded, len(scans), _errors(otlp), _reads(otlp)) == (
        local,
        2,
        {("hscan", "budget"): 1.0},
        {("snapshot", "fallback"): 1.0},
    )


def _large(snapshot: ListingSnapshot) -> ListingSnapshot:
    """`snapshot` with a body of 300,000 bytes in each record: each record is under the bound of
    a record, and two records pass a total bound of 512 KiB."""
    large = tuple(issue.model_copy(update={"body": "x" * 300_000}) for issue in snapshot.issues)
    return snapshot.model_copy(update={"issues": large})


def test_a_shared_load_past_its_total_bound_falls_back(
    tmp_path: Path, shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """The shared snapshot is newer than the local one and holds two records of about 300,000
    bytes of JSON each, each under the bound of a record. A reader store built with a total bound
    of 512 KiB stops the load, raises no error and takes the local snapshot."""
    from devops_cli.roadmap.stores.listing_shared import ValkeySnapshotStore

    local = _snapshot(STARTED - timedelta(hours=1), 1)
    FileSnapshotStore(tmp_path).save(local)
    _valkey_store(shared_valkey).save(_large(_snapshot(STARTED, 2, 1)))
    reader = ValkeySnapshotStore(shared_valkey, load_max_bytes=524_288)
    otlp.clear()

    loaded = _tiered(tmp_path, shared=lambda: reader).load(REPO)

    assert (loaded, _reads(otlp)) == (local, {("snapshot", "fallback"): 1.0})


def test_a_save_past_the_total_bound_writes_no_shared_copy(
    tmp_path: Path, valkey_server: FakeServer, shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """A snapshot of two records of about 300,000 bytes of JSON each passes the total bound of
    512 KiB of its writer store. The save writes no key that no load accepts, counts
    `oversize`, and writes the local file."""
    from devops_cli.roadmap.stores.listing_shared import ValkeySnapshotStore

    snapshot = _large(_snapshot(STARTED, 2, 1))
    writer = ValkeySnapshotStore(shared_valkey, load_max_bytes=524_288)

    _tiered(tmp_path, shared=lambda: writer).save(snapshot)

    assert (_keys(valkey_server), _writes(otlp), FileSnapshotStore(tmp_path).load(REPO)) == (
        [],
        {("snapshot", "oversize"): 1.0},
        snapshot,
    )


def _meta(server: FakeServer) -> bytes | None:
    """The `meta` field of the shared snapshot as Valkey holds it."""
    value: bytes | None = FakeValkey(server=server).hget(SNAPSHOT_KEY, "meta")
    return value


def test_a_save_of_the_records_that_the_shared_copy_holds_writes_no_record(
    tmp_path: Path, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """Two lanes of one process hold the same 1,200 records and watermark, with full reads at
    08:00 and 09:00, and a new process holds them too. After the first save of each lane, a save
    sends no record and no transaction, keeps `meta` as it is, and counts `unchanged`. Its read
    of `meta` and of the TTL is one pipeline, so only `EXPIRE` goes alone."""
    sent: list[str] = []
    lanes = _valkey_store(
        ValkeyCacheTier(
            valkey_client_on(valkey_server, after_command=lambda command: sent.append(command[0]))
        )
    )
    records = range(1200, 0, -1)
    older = _snapshot(STARTED, *records, full_at=STARTED - timedelta(hours=2))
    newer = _snapshot(STARTED, *records, full_at=STARTED - timedelta(hours=1))
    lane_a = _tiered(tmp_path / "a", shared=lambda: lanes)
    lane_b = _tiered(tmp_path / "b", shared=lambda: lanes)
    lane_a.save(older)
    lane_b.save(newer)
    first = _meta(valkey_server)
    sent.clear()
    otlp.clear()

    for _ in range(2):
        lane_a.save(older)
        lane_b.save(newer)
    new_process = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    _tiered(tmp_path / "c", shared=lambda: new_process).save(older)

    assert (set(sent), _meta(valkey_server) == first, _writes(otlp), _keys(valkey_server)) == (
        {"EXPIRE"},
        True,
        {("snapshot", "unchanged"): 5.0},
        [SNAPSHOT_KEY],
    )


def _compressing_store(
    tier: ValkeyCacheTier,
    sent: list[bytes],
    *,
    load_max_bytes: int = DEFAULT_BRAIN_SNAPSHOT_LOAD_MAX_BYTES,
) -> ValkeySnapshotStore:
    """A snapshot store over `tier` whose compressor appends each JSON that it gets to `sent`."""
    from devops_cli.roadmap.stores.listing_shared import ValkeySnapshotStore

    def compress(text: bytes) -> bytes:
        sent.append(text)
        return zlib.compress(text)

    return ValkeySnapshotStore(tier, load_max_bytes=load_max_bytes, compress=compress)


def _numbers(texts: list[bytes]) -> list[int]:
    """The issue number of each record JSON of `texts`."""
    return [json.loads(text)["number"] for text in texts]


def test_a_save_with_no_changed_record_compresses_no_record(
    shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """A store saves 1,200 records, and saves the same records again with the same watermark and
    full read. The second save counts `unchanged`, and its compressor gets no record."""
    sent: list[bytes] = []
    store = _compressing_store(shared_valkey, sent)
    store.save(_snapshot(STARTED, *range(1200, 0, -1)))
    sent.clear()
    otlp.clear()

    store.save(_snapshot(STARTED, *range(1200, 0, -1)))

    assert (_numbers(sent), _writes(otlp)) == ([], {("snapshot", "unchanged"): 1.0})


def test_an_older_save_compresses_no_record(
    valkey_server: FakeServer, shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """A store wrote the watermark 10:00, and saves a snapshot with one more record and the
    watermark 09:00. The save counts `older`, its compressor gets no record, and the shared
    snapshot keeps the watermark 10:00."""
    sent: list[bytes] = []
    store = _compressing_store(shared_valkey, sent)
    store.save(_snapshot(STARTED, 2, 1))
    sent.clear()
    otlp.clear()

    store.save(_snapshot(STARTED - timedelta(hours=1), 3, 2, 1))

    assert (_numbers(sent), _writes(otlp), _shared(valkey_server)) == (
        [],
        {("snapshot", "older"): 1.0},
        ("2026-01-01T10:00:00Z", ["2", "1"]),
    )


def _issue_2_changed() -> ListingSnapshot:
    snapshot = _snapshot(STARTED, 3, 2, 1)
    issues = tuple(
        issue.model_copy(update={"title": "Issue 2, changed"}) if issue.number == 2 else issue
        for issue in snapshot.issues
    )
    return snapshot.model_copy(update={"issues": issues})


def _issue_4_new() -> ListingSnapshot:
    return _snapshot(STARTED, 4, 3, 2, 1)


def _issue_1_removed() -> ListingSnapshot:
    return _snapshot(STARTED, 3, 2)


@pytest.mark.parametrize(
    ("later", "compressed"),
    [
        pytest.param(_issue_2_changed, [2], id="changed"),
        pytest.param(_issue_4_new, [4], id="new"),
        pytest.param(_issue_1_removed, [], id="removed"),
    ],
)
def test_a_save_compresses_only_the_records_that_it_sends(
    valkey_server: FakeServer, later: Callable[[], ListingSnapshot], compressed: list[int]
) -> None:
    """A store wrote issues 3, 2 and 1 with the watermark 09:00, and saves a snapshot of 10:00
    with one changed, new or removed record. Its compressor gets only the records that it sends,
    it writes no temporary key, the shared copy holds the snapshot, and its `meta` is the one that
    a new store writes for the same snapshot to an empty server."""
    written: list[str] = []

    def record(command: tuple[Any, ...]) -> None:
        if command[0] == "HSET":
            written.append(str(command[1]))

    sent: list[bytes] = []
    store = _compressing_store(
        ValkeyCacheTier(valkey_client_on(valkey_server, after_command=record)), sent
    )
    store.save(_snapshot(STARTED - timedelta(hours=1), 3, 2, 1))
    sent.clear()
    written.clear()
    snapshot = later()

    store.save(snapshot)

    empty = FakeServer(server_type="valkey")
    _valkey_store(ValkeyCacheTier(valkey_client_on(empty))).save(snapshot)
    reader = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    assert (
        _numbers(sent),
        [key for key in written if ":next:" in key],
        reader.load(REPO),
        _meta(valkey_server),
    ) == (compressed, [], snapshot, _meta(empty))


def test_a_delta_that_loses_its_transaction_writes_every_record_to_a_temporary_key(
    valkey_server: FakeServer,
) -> None:
    """A store read issues 3, 2 and 1 with the watermark 09:00, and saves a change to issue 2 with
    the watermark 10:00. Before the EXEC of its delta, another client writes issues 3 and 1 with
    the watermark 10:00. The delta writes nothing, and the store writes every record of its
    snapshot to a temporary key and RENAMEs it onto the snapshot key: its compressor gets issue 2
    for the delta and issues 3, 2 and 1 for the temporary key, and the shared copy holds the
    snapshot of the save."""
    _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server))).save(
        _snapshot(STARTED - timedelta(hours=1), 3, 2, 1)
    )
    other = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    sent: list[bytes] = []
    store = _compressing_store(
        ValkeyCacheTier(
            valkey_client_on(
                valkey_server,
                after_command=_between_watch_and_exec(lambda: other.save(_snapshot(STARTED, 3, 1))),
            )
        ),
        sent,
    )
    store.load(REPO)
    sent.clear()
    snapshot = _issue_2_changed()

    store.save(snapshot)

    reader = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    assert (_numbers(sent), reader.load(REPO), _keys(valkey_server)) == (
        [2, 3, 2, 1],
        snapshot,
        [SNAPSHOT_KEY],
    )


def _with_body(snapshot: ListingSnapshot, size: int) -> ListingSnapshot:
    """`snapshot` with a body of `size` bytes in each record."""
    issues = tuple(issue.model_copy(update={"body": "x" * size}) for issue in snapshot.issues)
    return snapshot.model_copy(update={"issues": issues})


def test_a_delta_past_the_total_bound_writes_nothing(
    valkey_server: FakeServer, shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """A store with a total bound of 512 KiB wrote two records of about 200,000 bytes of JSON
    each. It saves them again with a newer watermark and a new record of about 400,000 bytes. The
    save counts `oversize`, its compressor gets no record, and the shared copy stays as it was."""
    sent: list[bytes] = []
    store = _compressing_store(shared_valkey, sent, load_max_bytes=524_288)
    store.save(_with_body(_snapshot(STARTED - timedelta(hours=1), 2, 1), 200_000))
    first = (_meta(valkey_server), _shared(valkey_server))
    sent.clear()
    otlp.clear()
    kept = _with_body(_snapshot(STARTED, 2, 1), 200_000).issues
    new = _with_body(_snapshot(STARTED, 3), 400_000).issues
    later = _snapshot(STARTED).model_copy(update={"issues": (*new, *kept)})

    store.save(later)

    assert (_numbers(sent), _writes(otlp), (_meta(valkey_server), _shared(valkey_server))) == (
        [],
        {("snapshot", "oversize"): 1.0},
        first,
    )


def test_a_new_meta_of_the_same_records_during_a_load_keeps_the_shared_copy(
    tmp_path: Path, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """A writer saves the same 1,200 records with a newer full read while a cold process scans
    them. The reader still takes the shared copy, because the records that it read are the ones
    that the new `meta` names."""
    writer = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    records = range(1200, 0, -1)
    writer.save(_snapshot(STARTED, *records, full_at=STARTED - timedelta(hours=2)))

    def write_during_the_scan(command: tuple[Any, ...]) -> None:
        if command[0] == "HSCAN" and command[2] == 0:
            writer.save(_snapshot(STARTED, *records, full_at=STARTED - timedelta(hours=1)))

    reader = _valkey_store(
        ValkeyCacheTier(valkey_client_on(valkey_server, after_command=write_during_the_scan))
    )
    otlp.clear()

    loaded = _tiered(tmp_path, shared=lambda: reader).load(REPO)

    assert (None if loaded is None else len(loaded.issues), _reads(otlp)) == (
        1200,
        {("snapshot", "shared"): 1.0},
    )


def _naive_meta(server: FakeServer) -> None:
    """Write the times of `meta` with no UTC offset."""
    writer = FakeValkey(server=server)
    raw = writer.hget(SNAPSHOT_KEY, "meta")
    assert raw is not None
    meta = json.loads(raw)
    meta |= {"full_at": "2026-01-01T09:00:00", "watermark": "2026-01-01T10:00:00"}
    writer.hset(SNAPSHOT_KEY, "meta", json.dumps(meta))


def _expanding_record(server: FakeServer) -> None:
    """Write a record whose zlib value expands to more than 1 MiB of JSON."""
    from devops_cli.config.defaults import DEFAULT_BRAIN_VALUE_MAX_BYTES

    record = IssueRecord(
        number=2,
        title="Issue 2",
        url=f"https://github.com/{REPO}/issues/2",
        body="x" * DEFAULT_BRAIN_VALUE_MAX_BYTES,
        updated_at=STARTED,
    )
    FakeValkey(server=server).hset(
        SNAPSHOT_KEY, "2", zlib.compress(record.model_dump_json().encode())
    )


def _no_change(server: FakeServer) -> None:
    """Leave the shared copy as the writer wrote it."""


@pytest.mark.parametrize(
    ("spoil", "naive_record"),
    [
        pytest.param(_naive_meta, False, id="naive-meta"),
        pytest.param(_no_change, True, id="naive-record"),
        pytest.param(_expanding_record, False, id="record-past-the-bound"),
    ],
)
def test_a_shared_copy_with_a_time_with_no_offset_or_a_record_past_the_bound_is_a_miss(
    tmp_path: Path,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    spoil: Callable[[FakeServer], None],
    naive_record: bool,
) -> None:
    """The shared copy is newer than the local one, but its `meta` or a record holds a time with
    no UTC offset, or a record expands past 1 MiB. The load takes the local copy, and the next
    save replaces the shared copy."""
    local = _snapshot(STARTED - timedelta(hours=1), 1)
    FileSnapshotStore(tmp_path).save(local)
    shared = _snapshot(STARTED, 2, 1)
    if naive_record:
        naive_time = STARTED.replace(tzinfo=None) - timedelta(hours=1)
        naive = shared.issues[0].model_copy(update={"updated_at": naive_time})
        shared = shared.model_copy(update={"issues": (naive, *shared.issues[1:])})
    _valkey_store(shared_valkey).save(shared)
    spoil(valkey_server)

    loaded = _tiered(tmp_path).load(REPO)
    _tiered(tmp_path).save(_snapshot(STARTED + timedelta(hours=1), 3, 2, 1))

    assert (loaded, _shared(valkey_server)) == (local, ("2026-01-01T11:00:00Z", ["3", "2", "1"]))


def _signed_again(server: FakeServer, fields: Mapping[str, bytes]) -> None:
    """Replace the records of the shared copy with `fields`, the zlib values by field name, and
    write a `meta` whose digest names these fields, as another writer of the key can: a BLAKE2b
    digest of 16 bytes over each field name, a zero byte and the BLAKE2b digest of 16 bytes of the
    JSON of its record, in the order of the names."""
    writer = FakeValkey(server=server)
    raw = writer.hget(SNAPSHOT_KEY, "meta")
    assert raw is not None
    total = hashlib.blake2b(digest_size=16)
    for name in sorted(fields):
        record = hashlib.blake2b(zlib.decompress(fields[name]), digest_size=16).digest()
        total.update(name.encode() + b"\0" + record)
    meta = json.loads(raw) | {"digest": total.hexdigest()}
    writer.delete(SNAPSHOT_KEY)
    writer.hset(SNAPSHOT_KEY, mapping={"meta": json.dumps(meta), **fields})


def _issue_2_under_another_name(server: FakeServer) -> None:
    """Keep issue 2 under the field `02` only."""
    values = FakeValkey(server=server).hgetall(SNAPSHOT_KEY)
    _signed_again(server, {"02": values[b"2"], "1": values[b"1"]})


def _issue_2_under_two_names(server: FakeServer) -> None:
    """Keep issue 2 under the fields `2` and `02`."""
    values = FakeValkey(server=server).hgetall(SNAPSHOT_KEY)
    _signed_again(server, {"2": values[b"2"], "02": values[b"2"], "1": values[b"1"]})


@pytest.mark.usefixtures("shared_valkey")
@pytest.mark.parametrize(
    "spoil",
    [
        pytest.param(_issue_2_under_another_name, id="another-name"),
        pytest.param(_issue_2_under_two_names, id="two-names"),
    ],
)
def test_a_shared_copy_with_a_record_under_a_field_of_another_number_is_a_miss(
    tmp_path: Path, valkey_server: FakeServer, spoil: Callable[[FakeServer], None]
) -> None:
    """The shared copy is newer than the local one, but another writer keeps issue 2 under the
    field `02`, alone or as well as under `2`, with a `meta` whose digest names these fields. The
    load takes the local copy, and the next save of the process raises no error and replaces the
    shared copy."""
    local = _snapshot(STARTED - timedelta(hours=1), 1)
    FileSnapshotStore(tmp_path).save(local)
    _tiered(tmp_path / "writer").save(_snapshot(STARTED, 2, 1))
    _new_process()
    spoil(valkey_server)

    loaded = _tiered(tmp_path).load(REPO)
    _tiered(tmp_path).save(_snapshot(STARTED + timedelta(hours=1), 3, 2, 1))

    assert (loaded, _shared(valkey_server)) == (local, ("2026-01-01T11:00:00Z", ["3", "2", "1"]))


@pytest.mark.usefixtures("shared_valkey")
def test_a_repository_that_became_private_leaves_the_shared_tier(
    github_api: GitHubApiFake, tmp_path: Path, valkey_server: FakeServer, otlp: FakeCollector
) -> None:
    """A round of a public repository writes its shared copy. A round after the repository
    became private removes the key, uses no shared copy and counts `removed`."""
    from devops_cli.roadmap.stores.visibility import Visibility

    github_api.route("GET", FULL, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", OPEN, github_json([_issue(2), _issue(1)]))
    github_api.route("GET", _since("2026-01-01T08:59:00Z"), github_json([]))
    _round(_tiered(tmp_path))
    public_round = _keys(valkey_server)
    _new_process()
    otlp.clear()
    later = STARTED + timedelta(hours=1)

    _round(_tiered(tmp_path, at=later, visibility=lambda repo: Visibility.PRIVATE), at=later)

    assert (public_round, _keys(valkey_server), _reads(otlp), _writes(otlp)) == (
        [SNAPSHOT_KEY],
        [],
        {("snapshot", "private"): 1.0},
        {("snapshot", "removed"): 1.0, ("snapshot", "private"): 1.0},
    )


@pytest.mark.usefixtures("shared_valkey")
def test_one_shared_key_and_one_visibility_read_hold_a_repository_in_each_spelling(
    tmp_path: Path, valkey_server: FakeServer
) -> None:
    """GitHub names ignore case: a save as `Dan-Petty/DevOps-CLI` and a load as
    `dan-petty/devops-cli` use one key, and the visibility of the two is read once."""
    from devops_cli.roadmap.stores.listing_shared import repository_visibility
    from devops_cli.roadmap.stores.visibility import Visibility

    spelled = "Dan-Petty/DevOps-CLI"
    runner = RecordedGh({"isPrivate": {"data": {"repository": {"isPrivate": False}}}})
    _tiered(tmp_path / "a").save(_snapshot(STARTED, 2, 1).model_copy(update={"repo": spelled}))
    _new_process()

    loaded = _tiered(tmp_path / "b").load(REPO)
    answers = (
        repository_visibility(spelled, runner=runner),
        repository_visibility(REPO, runner=runner),
    )

    assert (
        _keys(valkey_server),
        None if loaded is None else [issue.number for issue in loaded.issues],
        answers,
        len(runner.calls),
    ) == ([SNAPSHOT_KEY], [2, 1], (Visibility.PUBLIC, Visibility.PUBLIC), 1)


def test_two_spellings_in_turn_in_one_process_write_one_temporary_key(
    valkey_server: FakeServer,
) -> None:
    """One store of a process saves six snapshots, each with one more record and a newer
    watermark, in turn as `Dan-Petty/DevOps-CLI` and `dan-petty/devops-cli`. The store knows the
    records of the one shared copy, so only the first save writes a temporary key, and the
    snapshot key holds the records of the last save."""
    written: list[str] = []

    def record(command: tuple[Any, ...]) -> None:
        if command[0] == "HSET":
            written.append(str(command[1]))

    store = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server, after_command=record)))
    spellings = ("Dan-Petty/DevOps-CLI", REPO)

    for count in range(1, 7):
        snapshot = _snapshot(STARTED + timedelta(minutes=count), *range(count, 0, -1))
        store.save(snapshot.model_copy(update={"repo": spellings[count % 2]}))

    temporary = {key for key in written if ":next:" in key}
    assert (len(temporary), _shared(valkey_server)) == (
        1,
        ("2026-01-01T10:06:00Z", ["6", "5", "4", "3", "2", "1"]),
    )


@pytest.mark.usefixtures("shared_valkey")
def test_a_load_counts_the_tier_that_gave_the_snapshot(tmp_path: Path, otlp: FakeCollector) -> None:
    """With no copy in either tier the load counts `source`. With the same watermark in both
    tiers, the local copy wins and the load counts `local`, not `source`."""
    snapshot = _snapshot(STARTED, 2, 1)
    empty = _tiered(tmp_path).load(REPO)
    _tiered(tmp_path).save(snapshot)

    loaded = _tiered(tmp_path).load(REPO)

    assert (empty, loaded, _reads(otlp)) == (
        None,
        snapshot,
        {("snapshot", "source"): 1.0, ("snapshot", "local"): 1.0},
    )


def test_the_lanes_of_one_process_scan_the_records_of_a_shared_copy_once(
    tmp_path: Path, valkey_server: FakeServer
) -> None:
    """Lane A of a process saves a newer watermark. Lane B, whose local copy is older, takes the
    shared copy that the store of the process holds: it reads `meta` and the TTL of the key in
    one pipeline, and sends no command alone, so no `HSCAN`."""
    sent: list[str] = []
    store = _valkey_store(
        ValkeyCacheTier(
            valkey_client_on(valkey_server, after_command=lambda command: sent.append(command[0]))
        )
    )
    lane_a = _tiered(tmp_path / "a", shared=lambda: store)
    lane_b = _tiered(tmp_path / "b", shared=lambda: store)
    lane_b.save(_snapshot(STARTED - timedelta(hours=1), 2, 1))
    lane_a.save(_snapshot(STARTED, 3, 2, 1))
    sent.clear()

    loaded = lane_b.load(REPO)

    assert (
        None if loaded is None else ([issue.number for issue in loaded.issues], loaded.watermark),
        sent,
    ) == (([3, 2, 1], STARTED), [])


def test_a_save_of_the_process_during_a_scan_keeps_the_records_that_it_wrote(
    valkey_server: FakeServer,
) -> None:
    """A store loads the shared copy of issues 3, 2 and 1 with the watermark 09:00. After its
    `HSCAN`, another lane of the same store saves issues 4, 3, 2 and 1 with the watermark 10:00.
    The load gives the records of 09:00, and a later save of a change to issue 2 compresses only
    issue 2 and writes no temporary key, because the store still knows the records of 10:00."""
    first = _snapshot(STARTED - timedelta(hours=1), 3, 2, 1)
    _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server))).save(first)
    scans: list[tuple[Any, ...]] = []
    written: list[str] = []

    def save_after_the_scan(command: tuple[Any, ...]) -> None:
        if command[0] == "HSCAN":
            scans.append(command)
            if len(scans) == 1:
                store.save(_issue_4_new())
        elif command[0] == "HSET":
            written.append(str(command[1]))

    sent: list[bytes] = []
    store = _compressing_store(
        ValkeyCacheTier(valkey_client_on(valkey_server, after_command=save_after_the_scan)), sent
    )
    loaded = store.load(REPO)
    sent.clear()
    written.clear()
    snapshot = _issue_2_changed()

    store.save(snapshot)

    reader = _valkey_store(ValkeyCacheTier(valkey_client_on(valkey_server)))
    assert (
        loaded,
        _numbers(sent),
        [key for key in written if ":next:" in key],
        reader.load(REPO),
    ) == (first, [2], [], snapshot)


def _two_loads_at_once(
    server: FakeServer, clock: ClockFake, *, shift: float = 0.0
) -> tuple[int, list[ListingSnapshot | None], list[bool]]:
    """Thread A and thread B of one store load the shared snapshot whose `meta` the main thread
    read. The first `HSCAN`, of thread A, waits until thread B reads the clock to start the
    budget of its load, and then moves the clock `shift` seconds. Gives the number of `HSCAN`
    commands, the snapshot that each thread gave, and whether each wait saw its event."""
    scans: list[tuple[Any, ...]] = []
    scanning = threading.Event()
    waiting = threading.Event()
    waits: list[bool] = []

    def hold_the_first_scan(command: tuple[Any, ...]) -> None:
        if command[0] != "HSCAN":
            return
        scans.append(command)
        if len(scans) == 1:
            scanning.set()
            waits.append(waiting.wait(THREAD_HANDOFF_BOUND_SECONDS))
            clock.shift(shift)

    def free_the_scan() -> None:
        if threading.current_thread().name == "lane-b":
            waiting.set()

    reader = _valkey_store(
        ValkeyCacheTier(valkey_client_on(server, after_command=hold_the_first_scan))
    )
    held = reader.meta(REPO)
    assert held is not None
    clock.after_each_reading(free_the_scan)
    loads: dict[str, ListingSnapshot | None] = {}

    def load() -> None:
        loads[threading.current_thread().name] = reader.records(REPO, held)

    lane_a = threading.Thread(target=load, name="lane-a")
    lane_b = threading.Thread(target=load, name="lane-b")
    lane_a.start()
    waits.append(scanning.wait(THREAD_HANDOFF_BOUND_SECONDS))
    lane_b.start()
    for lane in (lane_a, lane_b):
        lane.join(THREAD_HANDOFF_BOUND_SECONDS)
    return len(scans), [loads.get("lane-a"), loads.get("lane-b")], waits


def test_two_lanes_that_load_one_repository_at_the_same_time_send_one_hscan(
    valkey_server: FakeServer, shared_valkey: ValkeyCacheTier, clock: ClockFake
) -> None:
    """Thread A of a process loads a shared snapshot of 3 records, and its `HSCAN` waits until
    thread B of the same store starts the budget of its load of the same `meta`. B waits for the
    scan of A and takes its records: the server gets one `HSCAN`, and both loads give the
    snapshot."""
    snapshot = _snapshot(STARTED, 3, 2, 1)
    _valkey_store(shared_valkey).save(snapshot)

    assert _two_loads_at_once(valkey_server, clock) == (1, [snapshot, snapshot], [True, True])


def test_a_shared_load_that_passes_its_budget_in_its_last_hscan_falls_back(
    tmp_path: Path,
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    clock: ClockFake,
    otlp: FakeCollector,
) -> None:
    """The shared snapshot of 3 records is newer than the local one, and the clock moves 21 s
    during the only `HSCAN` of its load. The load stops in the inflate of the records, and the
    reader takes the local snapshot."""
    local = _snapshot(STARTED - timedelta(hours=1), 1)
    FileSnapshotStore(tmp_path).save(local)
    _valkey_store(shared_valkey).save(_snapshot(STARTED, 3, 2, 1))

    def slow(command: tuple[Any, ...]) -> None:
        if command[0] == "HSCAN":
            clock.shift(21)

    slow_tier = ValkeyCacheTier(valkey_client_on(valkey_server, after_command=slow))
    otlp.clear()

    loaded = _tiered(tmp_path, shared=lambda: _valkey_store(slow_tier)).load(REPO)

    assert (loaded, _errors(otlp), _reads(otlp)) == (
        local,
        {("hscan", "budget"): 1.0},
        {("snapshot", "fallback"): 1.0},
    )


def test_a_shared_load_that_passes_its_budget_in_the_validation_gives_no_snapshot(
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    clock: ClockFake,
    otlp: FakeCollector,
) -> None:
    """A store loads a shared snapshot of 3 records, and the `clock` fixture moves 21 s after the
    clock reading of the inflate of the last record. The load stops in the validation of the
    records: it gives no snapshot, sends one `HSCAN`, and counts its budget stop."""
    records = (3, 2, 1)
    _valkey_store(shared_valkey).save(_snapshot(STARTED, *records))
    sent: list[str] = []
    reader = _valkey_store(
        ValkeyCacheTier(
            valkey_client_on(valkey_server, after_command=lambda command: sent.append(command[0]))
        )
    )
    held = reader.meta(REPO)
    assert held is not None
    # The clock readings of the load before its validation: the start of its budget, the check
    # after the lock of the repository, and one check after each inflated record.
    last_inflate = 2 + len(records)
    readings: list[None] = []

    def move_after_the_last_inflate() -> None:
        readings.append(None)
        if len(readings) == last_inflate:
            clock.shift(21)

    clock.after_each_reading(move_after_the_last_inflate)
    otlp.clear()

    loaded = reader.records(REPO, held)

    assert (loaded, sent.count("HSCAN"), _errors(otlp)) == (None, 1, {("hscan", "budget"): 1.0})


def test_a_lane_that_waits_past_its_budget_sends_no_hscan(
    valkey_server: FakeServer,
    shared_valkey: ValkeyCacheTier,
    clock: ClockFake,
    otlp: FakeCollector,
) -> None:
    """The `HSCAN` of thread A waits until thread B starts the budget of its load of the same
    `meta`, and then the clock moves 21 s. A stops in the inflate of the records, and B stops
    after the lock with no scan: the server gets one `HSCAN`, both loads give no snapshot, and
    each counts its budget stop."""
    _valkey_store(shared_valkey).save(_snapshot(STARTED, 3, 2, 1))
    otlp.clear()

    loads = _two_loads_at_once(valkey_server, clock, shift=21)

    assert (loads, _errors(otlp)) == ((1, [None, None], [True, True]), {("hscan", "budget"): 2.0})


def test_shared_snapshot_discards_unknown_job_record_key(
    tmp_path: Path, valkey_server: FakeServer, shared_valkey: ValkeyCacheTier, otlp: FakeCollector
) -> None:
    """A shared snapshot record holding a removed `job_record` key such as `stage.restage` loads
    from the shared tier (`BrainRead.SHARED`) and drops the unknown key (#8449)."""
    from devops_cli.roadmap.stores.store import RefineRecordKey

    _tiered(tmp_path / "writer").save(_snapshot(STARTED, 1))
    _new_process()
    raw = {
        "number": 1,
        "title": "Issue 1",
        "url": f"https://github.com/{REPO}/issues/1",
        "job_record": {"stage.restage": "{}", "refine.next_step": "ready"},
    }
    _signed_again(valkey_server, {"1": zlib.compress(json.dumps(raw).encode())})
    otlp.clear()

    loaded = _tiered(tmp_path).load(REPO)

    assert loaded is not None
    assert (loaded.issues[0].job_record, _reads(otlp)) == (
        {RefineRecordKey.NEXT_STEP: "ready"},
        {("snapshot", "shared"): 1.0},
    )
