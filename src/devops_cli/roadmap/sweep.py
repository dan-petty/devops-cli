"""Cluster-scheduled reconcile sweep and one-shot metrics runner (#4574, ADR 0049).

Replaces the in-process Service poll and lane workers:
- `acquire_sweep_lock` serializes sweeps of one repository on
  `roadmap:v1:lock:sweep:<owner>/<name>` (renewed while running, fails closed with
  `SharedStateUnavailableError` / exit 75 when Valkey is unreachable). A sweep with no event does
  not wait for it.
- `SWEEP_ROWS` holds every deterministic row of `NO_MODEL_ROWS` except `metrics`, `github_status`
  and `cloudflare_status`, plus the unit-submit rows (`intake`, `refine`, `alternatives`, `task`).
- `round_interval_minutes` and `repo_tick_due` round intervals up to 5-minute ticks with a
  per-repository `index % 5` minute offset.
- `should_skip_near_cap` skips non-urgent rows (`metrics` and status pages first) near the shared
  GitHub request cap without waiting; `implement` and `recover` still run.
- `submit_sweep_workflow` creates a stateless `roadmap-sweep` Workflow, ignoring HTTP 409 and
  writing no due mark or sweep mark. A delivery that makes rows due gives its event to the
  Workflow, as a name of the fixed list `SWEEP_EVENTS` (#11132). The sweep then runs the rows of
  that event first, and it waits a bounded time for the lock.
- `run_metrics_sweep` reads the GitHub and Cloudflare status pages once across all repositories.
- `keep_going` lets a run go on after one failed row, status page or repository. A refused identity
  and `SharedStateUnavailableError` still end the run at once (#11128).
- `halt_on_refusal` writes the halt of the installation when GitHub refuses the identity, and
  `halted` tells a later run to send no GitHub request until a person removes the halt (#11130).
- `SweepLock.owned` ends the work on a repository when its sweep lost the lock (#11130).
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import shutil
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import MappingProxyType
from typing import Final

from devops_cli.config.constants import (
    CONST_ROADMAP_COMMENT_REPLY_KEY,
    CONST_ROADMAP_COMMENT_RETRY_KEY,
    CONST_ROADMAP_COMMENT_WEBHOOK_EVENTS,
    CONST_SERVICE_JOB_RESULT_SUCCESS,
    CONST_SERVICE_SOURCE_POLL,
    CONST_SERVICE_SOURCE_WEBHOOK,
)
from devops_cli.config.settings import load_settings
from devops_cli.exceptions import SharedStateUnavailableError
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, repo_ref_or_none
from devops_cli.k8s.cluster_job import (
    EVENT_LABEL,
    sweep_job_labels,
    sweep_job_name,
    sweep_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs, JobState
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.attempt_kill import raise_if_killed, sigterm_raises
from devops_cli.roadmap.implement.implement import comment_asks_retry
from devops_cli.roadmap.record_lock import (
    _RENEW_JOIN_TIMEOUT_SECONDS,
    _release_quietly,
    _resolve_state_client,
    run_renewal_loop,
)
from devops_cli.roadmap.run import (
    INTAKE_ROWS,
    MODEL_ROWS,
    NO_MODEL_ROWS,
    JobRow,
    identity_refused,
    repo_clone_path,
)
from devops_cli.roadmap.shared_state import _fails_closed, shared_state_of
from devops_cli.telemetry.instruments import ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP, emit
from devops_cli.valkey.client import ValkeyClient, ValkeyLock

logger = logging.getLogger(__name__)

SWEEP_LOCK_KIND: Final[str] = "lock:sweep"
ROW_METRICS: Final[str] = "metrics"
"""The name of the row that `run_metrics_sweep` counts for each repository."""
ABSENT_REPO_PREFIX: Final[str] = "roadmap:v1:absent:"
ABSENT_REPO_WAIT_DAYS: Final[int] = 7
SWEEP_TICK_MINUTES: Final[int] = 5
SWEEP_LOCK_TIMEOUT_SECONDS: Final[int] = 300
SWEEP_LOCK_RENEW_INTERVAL_SECONDS: Final[float] = 60.0
# How long the sweep of an event waits for the lock of another sweep: the time that a killed sweep
# keeps its lock. It is half of the `activeDeadlineSeconds` of the WorkflowTemplate (#11132).
SWEEP_EVENT_LOCK_WAIT_SECONDS: Final[float] = 300.0
SWEEP_EVENT_LOCK_POLL_SECONDS: Final[float] = 1.0
SWEEP_NEAR_CAP_RATIO: Final[float] = 0.15

SWEEP_EXCLUDED_ROWS: Final[frozenset[str]] = frozenset(
    {"metrics", "github_status", "cloudflare_status"}
)
SWEEP_ROWS: Final[tuple[JobRow, ...]] = (
    *(row for row in NO_MODEL_ROWS if row.name not in SWEEP_EXCLUDED_ROWS),
    *INTAKE_ROWS,
    *MODEL_ROWS,
)

type BatchKey = tuple[str, str, str]

SWEEP_EVENTS: Final[Mapping[str, BatchKey]] = MappingProxyType(
    {
        f"{event}.{action}": (source, event, action)
        for row in SWEEP_ROWS
        for source, event, action in row.batch_keys
        if source == CONST_SERVICE_SOURCE_WEBHOOK
    }
)
"""Each event that a Workflow can name, and the batch key that it stands for: the webhook keys that
the rows of the sweep declare. A Workflow holds one of these names or an empty text, and no text of
a payload (#11132)."""

# Priority order of non-urgent rows skipped near the shared request cap (metrics first).
_LOW_PRIORITY_ROWS: Final[frozenset[str]] = frozenset(
    {
        "metrics",
        "github_status",
        "cloudflare_status",
        "onboard",
        "redeliver",
        "inherit",
        "release_comments",
    }
)


@dataclass(frozen=True)
class SweepResult:
    """Outcome of one repository sweep attempt."""

    repo: str
    skipped_locked: bool = False
    ran: tuple[str, ...] = ()
    skipped_budget: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()


@dataclass(frozen=True)
class SweepSubmitResult:
    """Outcome of a stateless router wake-hint create of a `roadmap-sweep` Workflow. `joined` names
    the Workflow with no pod that does the work of this delivery too (#11132)."""

    created: str | None = None
    existed: str | None = None
    joined: str | None = None


@dataclass(frozen=True)
class MetricsSweepResult:
    """Outcome of one-shot metrics execution: `repos` holds each repository whose metrics the run
    collected, and `failed` each part that failed."""

    repos: tuple[str, ...] = field(default_factory=tuple)
    github_ok: bool = False
    cloudflare_ok: bool = False
    failed: tuple[str, ...] = ()


def _shared_state_outage(exc: BaseException) -> SharedStateUnavailableError | None:
    """The `SharedStateUnavailableError` that `exc` is, or that `exc` holds as a cause or as a
    member of a group. `run_due_jobs` puts the error of a row in the group of a `RoadmapRunError`."""
    if isinstance(exc, SharedStateUnavailableError):
        return exc
    held = exc.exceptions if isinstance(exc, BaseExceptionGroup) else (exc.__cause__,)
    outages = (_shared_state_outage(error) for error in held if error is not None)
    return next((outage for outage in outages if outage is not None), None)


@contextmanager
def keep_going(failed: list[str], part: str, repo: str | None = None) -> Iterator[None]:
    """Log an error of the block and add the name of the part to `failed`, so that the run goes on
    with its next part (#11128). The caller ends with status 1 when `failed` holds a part.

    Two errors still end the run at once. When GitHub refuses the identity, it refuses each later
    request too. When `valkey-roadmap` does not answer, no cap or lock holds. That error leaves
    its `RoadmapRunError`, so the exit status is 75 and the engine starts the run again. The log
    names the part that ended the run. A row ends its repository too, so each of the two has a line.

    A stop of the sweep ends the run too, also when the part changed or caught it (#11456). The
    part did not fail, so it has no line.
    """
    try:
        yield
        raise_if_killed()
    except Exception as exc:
        raise_if_killed()
        name = part if repo is None else f"{part} of {repo}"
        extra = {} if repo is None else {"repo": repo}
        outage = _shared_state_outage(exc)
        if outage is not None or identity_refused(exc):
            logger.warning(
                MESSAGES.roadmap.run_part_ended_run.format(part=name, error=outage or exc),
                extra=extra,
            )
            if outage is not None and outage is not exc:
                raise outage from outage.__cause__
            raise
        failed.append(name)
        logger.error(
            MESSAGES.roadmap.run_part_failed.format(part=name, error=exc),
            exc_info=True,
            extra=extra,
        )


def halted(repo: str) -> bool:
    """Whether a halt stops the GitHub requests of the installation of `repo`, with one log line
    that names the halt and the command that removes it (#11130). A process with no store of the
    roadmap state reads no halt."""
    state = shared_state_of(repo)
    if state is None or state.round_hold() != "halt":
        return False
    logger.warning(
        MESSAGES.roadmap.run_halted.format(
            repo=repo, key=state.halt_key, installation=state.installation
        ),
        extra={"repo": repo},
    )
    return True


@contextmanager
def halt_on_refusal(repo: str) -> Iterator[None]:
    """Write the halt of the installation of `repo` and one error line when GitHub refuses the
    identity in the block (#11130). The error leaves the block again, so `keep_going` ends the run.
    A process with no store of the roadmap state writes no halt."""
    try:
        yield
    except Exception as exc:
        state = shared_state_of(repo) if identity_refused(exc) else None
        if state is not None:
            identity = load_settings().service.github_app.bot_login or "unknown"
            kind = type(exc).__name__
            at = datetime.now(UTC).isoformat()
            state.halt(json.dumps({"identity": identity, "repo": repo, "kind": kind, "at": at}))
            logger.exception(
                MESSAGES.roadmap.run_identity_refused.format(
                    identity=identity,
                    kind=kind,
                    error=exc,
                    repo=repo,
                    installation=state.installation,
                ),
                extra={"repo": repo, "identity": identity},
            )
        raise


def sweep_lock_key(repo: str | RepoRef) -> str:
    """Return `roadmap:v1:lock:sweep:<owner>/<name>` built via `RepoRef.valkey_key`."""
    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    return ref.valkey_key(SWEEP_LOCK_KIND)


def round_interval_minutes(minutes: int) -> int:
    """Round an interval in minutes up to the next 5-minute tick (minimum 5)."""
    if minutes <= SWEEP_TICK_MINUTES:
        return SWEEP_TICK_MINUTES
    return math.ceil(minutes / SWEEP_TICK_MINUTES) * SWEEP_TICK_MINUTES


def repo_tick_due(now_minute: int, interval_minutes: int, *, repo_index: int) -> bool:
    """Return whether `now_minute` matches `interval_minutes` offset by `repo_index % 5`."""
    rounded = round_interval_minutes(interval_minutes)
    offset = repo_index % SWEEP_TICK_MINUTES
    return ((now_minute - offset) % rounded) == 0


def should_skip_near_cap(
    row_name: str,
    *,
    remaining_ratio: float | None,
    threshold: float = SWEEP_NEAR_CAP_RATIO,
) -> bool:
    """True when `row_name` is non-urgent and the shared request window is near its cap."""
    if remaining_ratio is None or remaining_ratio >= threshold:
        return False
    return row_name in _LOW_PRIORITY_ROWS


@dataclass(frozen=True)
class SweepLock:
    """The lock that a sweep holds on its repository. A process with no store of the roadmap state
    has no lock to lose."""

    key: str = ""
    lock: ValkeyLock | None = None

    def owned(self) -> bool:
        """Whether the store still holds the lock for this sweep. The renewal of the lock can fail,
        and then a second sweep can start on the same clone (#11130)."""
        if self.lock is None:
            return True
        with _fails_closed(f"the sweep lock {self.key}"):
            return self.lock.owned()


@contextmanager
def acquire_sweep_lock(
    repo: str | RepoRef,
    *,
    client: ValkeyClient | None = None,
    timeout: int = SWEEP_LOCK_TIMEOUT_SECONDS,
    renew_interval: float = SWEEP_LOCK_RENEW_INTERVAL_SECONDS,
    wait: float = 0.0,
) -> Iterator[SweepLock | None]:
    """Acquire the Valkey lock for `repo`, failing closed on Valkey errors.

    Yields the lock when this sweep has it, or None when another sweep holds it. The
    acquire is non-blocking, or waits at most `wait` seconds for the other sweep (#11132). A
    SIGTERM while the block holds the lock raises `AttemptKilled`, so the lock is released before
    the process ends (#11404).
    """
    active_client = _resolve_state_client(client)
    if active_client is None:
        yield SweepLock()
        return

    key = sweep_lock_key(repo)
    lock = active_client.lock(
        key, timeout=timeout, sleep=SWEEP_EVENT_LOCK_POLL_SECONDS, thread_local=False
    )
    with _fails_closed(f"the sweep lock {key}"):
        acquired = bool(
            lock.acquire(blocking=True, blocking_timeout=wait)
            if wait
            else lock.acquire(blocking=False)
        )
    if not acquired:
        yield None
        return

    stop_event = threading.Event()
    renewer = threading.Thread(
        target=run_renewal_loop,
        args=(lock, stop_event),
        kwargs={"interval": renew_interval, "timeout": timeout},
        name=f"sweep-lock-renew-{RepoRef(repo).repo_label if isinstance(repo, str) else repo.repo_label}",
        daemon=True,
    )
    renewer.start()
    try:
        with sigterm_raises():
            yield SweepLock(key, lock)
    finally:
        stop_event.set()
        renewer.join(timeout=_RENEW_JOIN_TIMEOUT_SECONDS)
        _release_quietly(lock, key)


def run_sweep_for_repo(
    repo: str,
    *,
    client: ValkeyClient | None = None,
    due_names: Sequence[str] | None = None,
    remaining_ratio: Callable[[], float | None] | None = None,
    orphan_check: Callable[[], object] | None = None,
    step_runner: Callable[[str], object] | None = None,
    reread_item: Callable[[str], object] | None = None,
    event: str = "",
) -> SweepResult:
    """Execute one locked reconcile sweep pass for `repo` in pipeline order.

    A pass of an `event` waits `SWEEP_EVENT_LOCK_WAIT_SECONDS` for the lock, because no later
    sweep knows the event. A pass with no event leaves at once: the next one does its work
    (#11132).

    `remaining_ratio` gives the free part of the request limit. The pass calls it after it has the
    lock, because the other sweep spends requests during the wait.

    A failed row does not stop the rows after it. A pass with a failed row is not complete, so it
    sends no success time (#11128). A pass that lost its lock starts no later row, and it is not
    complete either (#11130).
    """
    wait = SWEEP_EVENT_LOCK_WAIT_SECONDS if event else 0.0
    with acquire_sweep_lock(repo, client=client, wait=wait) as held:
        if held is None:
            if event:
                logger.warning(
                    MESSAGES.roadmap.sweep_event_lock_held.format(
                        event=event, repo=repo, seconds=f"{wait:g}"
                    ),
                    extra={"repo": repo},
                )
            else:
                logger.info("Sweep skipped for %s: lock already held", repo)
            return SweepResult(repo=repo, skipped_locked=True)

        free_ratio = remaining_ratio() if remaining_ratio is not None else None
        failed: list[str] = []
        if orphan_check is not None:
            with keep_going(failed, "orphan check", repo):
                orphan_check()

        names = tuple(due_names) if due_names is not None else tuple(row.name for row in SWEEP_ROWS)
        ran: list[str] = []
        skipped_budget: list[str] = []
        for name in names:
            if should_skip_near_cap(name, remaining_ratio=free_ratio):
                skipped_budget.append(name)
                continue
            if not held.owned():
                failed.append(f"lock of {repo}")
                logger.error(
                    MESSAGES.roadmap.sweep_lock_lost.format(repo=repo, key=held.key, row=name),
                    extra={"repo": repo},
                )
                break
            with keep_going(failed, f"row {name}", repo):
                if step_runner is not None:
                    step_runner(name)
                if reread_item is not None:
                    reread_item(name)
                ran.append(name)
        if not failed:
            emit(
                ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP,
                datetime.now(UTC).timestamp(),
                {"repo": RepoRef(repo).key},
            )
        return SweepResult(
            repo=repo,
            skipped_locked=False,
            ran=tuple(ran),
            skipped_budget=tuple(skipped_budget),
            failed=tuple(failed),
        )


def sweep_event(event: str, action: str, *, comment: str | None = None) -> str:
    """The name in `SWEEP_EVENTS` of a delivery, or an empty text when it makes no row due. The
    text of a comment on an issue gives one of two names: a retry command or a reply (#11132)."""
    if comment is not None and event in CONST_ROADMAP_COMMENT_WEBHOOK_EVENTS:
        _, event, action = (
            CONST_ROADMAP_COMMENT_RETRY_KEY
            if comment_asks_retry(comment)
            else CONST_ROADMAP_COMMENT_REPLY_KEY
        )
    name = f"{event}.{action}"
    return name if name in SWEEP_EVENTS else ""


def known_sweep_event(event: str) -> str:
    """`event` when `SWEEP_EVENTS` holds it, else an empty text and a warning. A Service of another
    version can name an event that this image does not know, and the sweep still runs (#11132)."""
    if event and event not in SWEEP_EVENTS:
        logger.warning(MESSAGES.roadmap.sweep_event_unknown.format(event=event))
        return ""
    return event


def rows_of_event_first(event: str) -> tuple[str, ...]:
    """The names of the rows of a sweep, with the rows that `event` makes due before the others,
    because no later sweep knows the event. When the deadline ends the sweep before such a row, the
    row runs at its interval (#11132)."""
    key = SWEEP_EVENTS.get(event)
    return tuple(row.name for row in sorted(SWEEP_ROWS, key=lambda row: key not in row.batch_keys))


def row_batch(row: JobRow, event: str) -> dict[BatchKey, int]:
    """The batch of `row` in a sweep of `event`: the key of the event for a row that declares it,
    else the poll key (#11132)."""
    key = SWEEP_EVENTS.get(event)
    if key is not None and key in row.batch_keys:
        return {key: 1}
    return {(CONST_SERVICE_SOURCE_POLL, "", ""): 1}


def _sweep_with_no_pod(ref: RepoRef, event: str, api: ClusterJobs) -> str | None:
    """The name of a sweep of `ref` that has no pod yet and does the work of a delivery of `event`,
    or None. The controller sets the start time of a Workflow when it leaves the queue of the
    mutex, so such a sweep reads GitHub after this delivery. Each sweep does the work of a delivery
    with no event."""
    labels = sweep_job_labels(ref)
    if event:
        labels[EVENT_LABEL] = event
    return next(
        (
            job.name
            for job in api.list_workflows(labels)
            if job.state is JobState.RUNNING and job.started is None
        ),
        None,
    )


def submit_sweep_workflow(
    repo: str,
    *,
    event: str = "",
    delivery: str = "",
    now: datetime | None = None,
    jobs: ClusterJobs | None = None,
) -> SweepSubmitResult:
    """Create one stateless `roadmap-sweep` Workflow for `repo`, and write no due mark or sweep
    mark (#4574, ADR 0049).

    A delivery with no `event` creates at most one Workflow for each 5-minute tick. A delivery of
    an `event` of `SWEEP_EVENTS` creates one of its own, named from its `delivery` id. A delivery
    joins a sweep that has no pod yet and does the same work, so a burst makes one sweep that runs
    and one that waits. HTTP 409 means that the Workflow of this delivery exists (#11132).
    """
    ref = RepoRef(repo)
    name = sweep_job_name(ref, now or datetime.now(UTC), event=event, delivery=delivery)
    api = jobs or ClusterJobs()
    if (waiting := _sweep_with_no_pod(ref, event, api)) is not None:
        return SweepSubmitResult(joined=waiting)
    try:
        api.create_workflow(sweep_workflow(ref, name, event=event))
    except ClusterJobExistsError:
        return SweepSubmitResult(existed=name)
    return SweepSubmitResult(created=name)


@dataclass(frozen=True)
class AbsentRepoCleanupResult:
    """Outcome of absent repository tracking and 7-day cleanup (#4603)."""

    waiting: tuple[str, ...] = ()
    cleared: tuple[str, ...] = ()
    cleaned: tuple[str, ...] = ()
    deleted_keys: int = 0
    removed_clones: tuple[str, ...] = ()


def absent_repo_waiting_key(repo: str | RepoRef) -> str:
    """Return `roadmap:v1:absent:<sha256>` with no `/` so `RepoRef.valkey_patterns` skips it."""
    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    digest = hashlib.sha256(ref.key.encode("utf-8")).hexdigest()
    return f"{ABSENT_REPO_PREFIX}{digest}"


def _decode_str(raw: bytes | str) -> str:
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw


def _scan_unique_keys(client: ValkeyClient, pattern: str) -> set[str]:
    """Scan all keys matching `pattern` and de-duplicate repeated `SCAN` entries."""
    found: set[str] = set()
    cursor: int = 0
    while True:
        raw_cursor, batch = client.scan(cursor=cursor, match=pattern)
        for item in batch:
            found.add(_decode_str(item))
        next_cursor = int(raw_cursor) if isinstance(raw_cursor, (int, bytes, str)) else 0
        if next_cursor == 0:
            return found
        cursor = next_cursor


def _extract_repo_key(valkey_key: str) -> str | None:
    """Return the casefolded `owner/name` segment of a `roadmap:v1:<kind>:<owner>/<name>...` key."""
    if valkey_key.startswith(ABSENT_REPO_PREFIX):
        return None
    parts = valkey_key.split(":")
    if len(parts) < 4 or parts[0] != "roadmap" or parts[1] != "v1":
        return None
    ref = repo_ref_or_none(parts[3])
    return None if ref is None else ref.key


def _load_waiting_records(client: ValkeyClient) -> dict[str, tuple[str, datetime]]:
    """Read existing `roadmap:v1:absent:*` waiting records keyed by casefolded `owner/name`."""
    records: dict[str, tuple[str, datetime]] = {}
    for wkey in sorted(_scan_unique_keys(client, f"{ABSENT_REPO_PREFIX}*")):
        raw = client.get(wkey)
        if raw is None:
            continue
        parsed = json.loads(_decode_str(raw))
        repo_key = str(parsed["repo"]).casefold()
        first_absent = datetime.fromisoformat(str(parsed["first_absent_at"]))
        if first_absent.tzinfo is None:
            first_absent = first_absent.replace(tzinfo=UTC)
        records[repo_key] = (wkey, first_absent)
    return records


_BRAIN_KEY_PREFIX: Final[str] = "roadmap:v1:brain-"


def _unlink_absent_repo(
    client: ValkeyClient,
    ref: RepoRef,
    wkey: str,
    *,
    data_dir: Path | None,
    brain_client: ValkeyClient | None = None,
) -> tuple[int, str | None]:
    """Unlink unique keys matching both `RepoRef.valkey_patterns`, delete clone, and drop waiting key.

    When `brain_client` is given, `roadmap:v1:brain-*` keys are unlinked through it so the `sweep`
    Valkey user keeps read-only access to brain keys (#11134).
    """
    to_delete: set[str] = set()
    for pattern in ref.valkey_patterns:
        to_delete.update(_scan_unique_keys(client, pattern))
    repo_deleted = 0
    for key in sorted(to_delete):
        target = (
            brain_client
            if (brain_client is not None and key.startswith(_BRAIN_KEY_PREFIX))
            else client
        )
        repo_deleted += int(target.unlink(key) or 0)
    removed_clone: str | None = None
    if data_dir is not None:
        clone_dir = repo_clone_path(data_dir, ref.key)
        if clone_dir.exists():
            shutil.rmtree(clone_dir)
            removed_clone = str(clone_dir)
    client.unlink(wkey)
    logger.info(
        "Cleaned up absent repository %s: deleted %d keys, removed clone=%s",
        ref.key,
        repo_deleted,
        removed_clone is not None,
    )
    return repo_deleted, removed_clone


def cleanup_absent_repositories(
    configured_repos: Sequence[str],
    *,
    client: ValkeyClient | None = None,
    brain_client: ValkeyClient | None = None,
    data_dir: Path | None = None,
    now: datetime | None = None,
    wait_days: int = ABSENT_REPO_WAIT_DAYS,
) -> AbsentRepoCleanupResult:
    """Track absent repositories in `valkey-roadmap` and delete their data after `wait_days`.

    - Named repositories in `configured_repos` keep all keys/clones and clear any waiting key.
    - First observation of an absent repository writes `roadmap:v1:absent:<sha256>` with the
      casefolded `owner/name` and timestamp, deleting nothing.
    - After `wait_days`, collects unique keys matching both `RepoRef.valkey_patterns`, unlinks
      each once, removes the clone that the sweep keeps (`repo_clone_path`), deletes the waiting
      key, and logs exactly one INFO line naming the repository.
    - An empty `configured_repos` shows a fault of the settings, so it changes nothing: no
      repository starts to wait and none is deleted (#11129).
    - Leaves `valkey-devops` untouched.
    """
    active_client = _resolve_state_client(client)
    if active_client is None:
        return AbsentRepoCleanupResult()

    moment = now or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    configured = {RepoRef(r).key: RepoRef(r) for r in configured_repos}
    if not configured:
        logger.warning(MESSAGES.roadmap.cleanup_no_repositories)
        return AbsentRepoCleanupResult()
    waiting_records = _load_waiting_records(active_client)
    discovered = {
        extracted
        for key in _scan_unique_keys(active_client, "roadmap:v1:*")
        if (extracted := _extract_repo_key(key)) is not None
    }
    cleared: list[str] = []
    for repo_key in sorted(set(configured) & set(waiting_records)):
        active_client.unlink(waiting_records[repo_key][0])
        cleared.append(repo_key)

    waiting: list[str] = []
    cleaned: list[str] = []
    removed_clones: list[str] = []
    deleted_keys = 0
    threshold = timedelta(days=wait_days)
    for repo_key in sorted((discovered | set(waiting_records)) - set(configured)):
        ref = RepoRef(repo_key)
        wkey = absent_repo_waiting_key(ref)
        record = waiting_records.get(repo_key)
        if record is None:
            payload = json.dumps({"repo": ref.key, "first_absent_at": moment.isoformat()})
            active_client.set(wkey, payload)
            waiting.append(ref.key)
        elif moment - record[1] < threshold:
            waiting.append(ref.key)
        else:
            repo_deleted, removed_clone = _unlink_absent_repo(
                active_client, ref, wkey, data_dir=data_dir, brain_client=brain_client
            )
            deleted_keys += repo_deleted
            cleaned.append(ref.key)
            if removed_clone is not None:
                removed_clones.append(removed_clone)

    return AbsentRepoCleanupResult(
        waiting=tuple(waiting),
        cleared=tuple(cleared),
        cleaned=tuple(cleaned),
        deleted_keys=deleted_keys,
        removed_clones=tuple(removed_clones),
    )


def _run_repo_metrics(repo: str, run_repo_metrics: Callable[[str], object]) -> None:
    """Run the metrics of `repo`, and count the job of the row `metrics`: `success`, with the
    severity of the warnings that the run logged, or the result, severity and class of its error.
    The error leaves this function again, so `keep_going` keeps its rules."""
    from devops_cli.roadmap.run import _count_job
    from devops_cli.roadmap.work_span import failed_class, failed_result, failed_severity
    from devops_cli.telemetry.logging_bridge import counted_warnings
    from devops_cli.telemetry.severity import run_severity

    try:
        with counted_warnings() as warned_of:
            run_repo_metrics(repo)
    except Exception as exc:
        _count_job(repo, ROW_METRICS, failed_result(exc), failed_severity(exc), failed_class(exc))
        raise
    _count_job(
        repo,
        ROW_METRICS,
        CONST_SERVICE_JOB_RESULT_SUCCESS,
        run_severity(warnings=warned_of()),
    )


def run_metrics_sweep(
    repos: Sequence[str],
    *,
    fetch_github: Callable[[], str] | None = None,
    fetch_cloudflare: Callable[[], str] | None = None,
    emit_status: Callable[[str, str, str], object] | None = None,
    run_repo_metrics: Callable[[str], object] | None = None,
) -> MetricsSweepResult:
    """Read each status page once across `repos`, record it, and run metrics for each repo. A failed
    page or repository does not stop the others (#11128). A repository whose installation is halted
    gets no metrics, because only the status pages need no identity (#11130)."""
    failed: list[str] = []
    statuses: dict[str, str] = {}
    for source, fetch in (("github", fetch_github), ("cloudflare", fetch_cloudflare)):
        if fetch is not None:
            with keep_going(failed, f"status page {source}"):
                statuses[source] = fetch()
    collected: list[str] = []
    for repo in repos:
        with keep_going(failed, "metrics", repo), halt_on_refusal(repo):
            if emit_status is not None:
                for source, status in statuses.items():
                    emit_status(status, source, repo)
            if halted(repo):
                continue
            if run_repo_metrics is not None:
                _run_repo_metrics(repo, run_repo_metrics)
            collected.append(repo)
    return MetricsSweepResult(
        repos=tuple(collected),
        github_ok="github" in statuses,
        cloudflare_ok="cloudflare" in statuses,
        failed=tuple(failed),
    )


__all__ = [
    "ABSENT_REPO_PREFIX",
    "ABSENT_REPO_WAIT_DAYS",
    "SWEEP_EVENTS",
    "SWEEP_EXCLUDED_ROWS",
    "SWEEP_LOCK_KIND",
    "SWEEP_NEAR_CAP_RATIO",
    "SWEEP_ROWS",
    "SWEEP_TICK_MINUTES",
    "AbsentRepoCleanupResult",
    "MetricsSweepResult",
    "SweepLock",
    "SweepResult",
    "SweepSubmitResult",
    "absent_repo_waiting_key",
    "acquire_sweep_lock",
    "cleanup_absent_repositories",
    "halt_on_refusal",
    "halted",
    "keep_going",
    "known_sweep_event",
    "repo_tick_due",
    "round_interval_minutes",
    "row_batch",
    "rows_of_event_first",
    "run_metrics_sweep",
    "run_sweep_for_repo",
    "should_skip_near_cap",
    "submit_sweep_workflow",
    "sweep_event",
    "sweep_lock_key",
]
