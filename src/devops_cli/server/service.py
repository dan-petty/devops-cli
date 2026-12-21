"""Continuous background service mode engine for devops-cli."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
from collections import deque
from collections.abc import (
    AsyncIterator,
    Callable,
    Collection,
    Coroutine,
    Iterable,
    Mapping,
    Sequence,
)
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.telemetry import TelemetryConfig
from opentelemetry.trace import TracerProvider
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    GCCollector,
    PlatformCollector,
    ProcessCollector,
    disable_created_metrics,
    generate_latest,
    start_http_server,
)
from pydantic import BaseModel, ConfigDict, TypeAdapter
from pydantic import ValidationError as MalformedRecordError

from devops_cli import __version__
from devops_cli.ai.client import network
from devops_cli.config.constants import (
    CONST_POD_NAME_ENV,
    CONST_POD_NAMESPACE_ENV,
    CONST_ROADMAP_API_OPENAPI_PATH,
    CONST_SERVICE_JOB_PROBE_SECONDS,
    CONST_SERVICE_LANE_DEFAULT,
    CONST_SERVICE_LANE_IMPLEMENT_DEADLINE,
    CONST_SERVICE_METRIC_CLOCK_SKEW_SECONDS,
    CONST_SERVICE_METRIC_HALTED,
    CONST_SERVICE_METRIC_IDENTITY_REFUSED,
    CONST_SERVICE_METRIC_JOB_SECONDS,
    CONST_SERVICE_METRIC_JOB_START_TIMESTAMP,
    CONST_SERVICE_METRIC_QUEUE_DEPTH,
    CONST_SERVICE_METRIC_ROUND_FAILURES,
    CONST_SERVICE_METRIC_SENTINEL_MISSING,
    CONST_SERVICE_METRIC_STATE_UNKEPT,
    CONST_SERVICE_METRIC_TRIGGERS,
    CONST_SERVICE_PROBE_PATHS,
    CONST_SERVICE_ROWS_LEASE_NAME,
    CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
    CONST_SERVICE_SHARED_STATE_WAIT_SLICE_SECONDS,
    CONST_SERVICE_SOURCE_POLL,
    CONST_SERVICE_SOURCE_WEBHOOK,
    CONST_SERVICE_START_GATE_RETRY_SECONDS,
    CONST_SERVICE_STOP_CUT_SECONDS,
    CONST_SERVICE_STOP_DRAIN_SECONDS,
    CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS,
)
from devops_cli.config.defaults import DEFAULT_REST_HOST
from devops_cli.config.settings import (
    ServiceConfig,
    Settings,
    get_service_github_app_webhook_secret,
    load_settings,
)
from devops_cli.core import clock
from devops_cli.exceptions import (
    ConfigurationError,
    DevOpsCLIError,
    GitNetworkError,
    RoadmapRunError,
    SharedStateUnavailableError,
    ended_by_stop,
)
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.rate_limiter import set_request_gate
from devops_cli.github.repo_ref import RepoRef, metric_repo_value, repo_ref_or_none
from devops_cli.github.request_scope import request_scope
from devops_cli.k8s.lease import LeaseHolder
from devops_cli.lang import MESSAGES
from devops_cli.models.webhooks import issue_left
from devops_cli.roadmap.pause import (
    format_utc_iso,
    read_maintenance_pause,
    service_poll_context,
)
from devops_cli.roadmap.service_stop import begin_service_stop
from devops_cli.roadmap.shared_state import (
    SENTINEL_KEY,
    DeliveryMarks,
    RequestLimits,
    RequestWindows,
    SharedState,
)
from devops_cli.server.counter_series import prime_service_counters
from devops_cli.server.routes.webhooks import (
    WebhookConsumer,
    create_webhook_router,
)
from devops_cli.telemetry.library_spans import install_library_spans
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.telemetry.propagation import TraceContext, inject_headers
from devops_cli.telemetry.repo_context import repo_scope
from devops_cli.telemetry.tracer import get_tracer
from devops_cli.valkey.cache import roadmap_state_tier

if TYPE_CHECKING:
    from wsgiref.simple_server import WSGIServer

    from devops_cli.roadmap.run import LaneSpec

logger = logging.getLogger(__name__)


class TriggerBatch(BaseModel):
    """Immutable batch of coalesced repository trigger events, with the subjects that the
    triggers name: the numbers of the issues that their events are about (#5553). `left` holds
    the subjects of the deliveries that say that their issue left the repository (`issue_left`),
    so the round of the lane drops the records of those numbers (#7337)."""

    model_config = ConfigDict(frozen=True)

    repo: str
    counts: dict[tuple[str, str, str], int]
    first_at: datetime
    last_at: datetime
    subjects: frozenset[int] = frozenset()
    left: frozenset[int] = frozenset()


class WorkerRound(BaseModel):
    """The execution window and outcome of one round run by a worker (#1395)."""

    model_config = ConfigDict(frozen=True)

    start: datetime
    end: datetime
    result: str


class LaneStatus(BaseModel):
    """The live execution state of one repository lane (#1395)."""

    model_config = ConfigDict(frozen=True)

    repo: str
    lane: str
    active: bool
    pending_triggers: int
    last_round: WorkerRound | None = None


PauseReader = Callable[[Exception], datetime | None]
"""Reads the time a failed round's error names, before which no round starts, or None."""

IdentityReader = Callable[[Exception], bool]
"""Reads whether a failed round's error says GitHub refused the Service's identity."""

LaneJob = Callable[[TriggerBatch], None]
"""What one lane of a repository runs for each batch of its triggers. A lane is one worker with
its trigger queue for each repository; the roadmap Service runs one lane for each row of its due
table by default (#5553)."""


def round_loop(counts: Mapping[tuple[str, str, str], int]) -> str:
    """The loop that the round of a batch with the trigger `counts` sends its own GitHub requests
    for, the `row` that they count under (#6012): `webhook` when a trigger is a webhook delivery,
    else `poll`. Each job row of the round names its own row."""
    if all(source == CONST_SERVICE_SOURCE_POLL for source, _, _ in counts):
        return CONST_SERVICE_SOURCE_POLL
    return CONST_SERVICE_SOURCE_WEBHOOK


def default_service_job(batch: TriggerBatch) -> None:
    """Default fallback job executing for repository events when no custom handler is given."""
    logger.info(
        "Service job triggered for repository: %s with %d trigger types",
        batch.repo,
        len(batch.counts),
        extra={"repo": batch.repo},
    )


def no_round_pause(_exc: Exception) -> datetime | None:
    """A failed round names no time to wait for: how the engine reads an error when the
    service gives no other reader."""
    return None


def no_identity_refusal(_exc: Exception) -> bool:
    """A failed round never says GitHub refused the identity: how the engine reads an error when
    the service gives no other reader."""
    return False


def read_state_record[T](record: Path, adapter: TypeAdapter[T], empty: T) -> T:
    """What the Service kept in `record` before it last stopped, or `empty` when there is no
    record. A record that cannot be read raises, naming it and the remedy, rather than reading as
    empty: an empty one would let the Service send what the record holds back (#2474)."""
    if not record.exists():
        return empty
    try:
        return adapter.validate_json(record.read_bytes())
    except (OSError, MalformedRecordError) as exc:
        reason = str(exc).splitlines()[0][:200]
        raise RoadmapRunError(
            MESSAGES.serve.state_unreadable.format(record=record, reason=reason),
            details={"path": str(record)},
        ) from exc


class StateRecord(StrEnum):
    """The state records that the Service keeps on its volume: the value is the label `record` of
    the gauge `devops_cli_service_state_unkept` (#4048, #4563). The Service sets the gauge to 0 for
    each record when it starts, so each series exists before the first write of its record
    (#10698)."""

    LEDGER = "ledger"


def prime_state_gauges() -> None:
    """Set the gauge `devops_cli_service_state_unkept` to 0 for each `StateRecord` when the Service
    starts, so each series exists before the first write of its record (#10698)."""
    for kind in StateRecord:
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_STATE_UNKEPT, 0.0, labels={"record": kind})


def keep_state_record(record: Path, kind: StateRecord, payload: object) -> None:
    """Write `payload` to `record` atomically. A record that cannot be written is one error log
    line: the Service goes on with what it holds in memory, which a restart does not keep. The
    gauge `devops_cli_service_state_unkept` of `kind` is 1 after a write error and 0 after the
    next write that works (#4048). The Service sets the gauge to 0 for each record when it starts,
    so the series exists before the first write of a record (#10698)."""
    from devops_cli.output.file_writer import write_json_file

    try:
        write_json_file(record, payload, indent=2, atomic=True)
    except OSError as exc:
        logger.error(
            MESSAGES.serve.state_unkept.format(record=record, kind=type(exc).__name__, error=exc),
            exc_info=True,
        )
        unkept = 1.0
    else:
        unkept = 0.0
    GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_STATE_UNKEPT, unkept, labels={"record": kind})


class RoundPause:
    """Round-start gate backed by `SharedState` in `valkey-roadmap` (#1400, #1532, #4563).

    Reads `round_hold` and `clock_skew` from `valkey-roadmap` at the start of each round, writes
    GraphQL holds (`hold_graphql`) and identity halts (`halt`) through `SharedState`, and reports
    the halt, clock skew and missing-sentinel gauges. Fails closed (`SharedStateUnavailableError`,
    exit 75) when `valkey-roadmap` does not answer within `wait_seconds` or lacks its sentinel.
    """

    def __init__(
        self,
        clock: Callable[[], datetime],
        reader: PauseReader = no_round_pause,
        refusal: IdentityReader = no_identity_refusal,
        identity: str = "unknown",
        *,
        shared_state: SharedState | None = None,
        wait_seconds: float = CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._clock = clock
        self._reader = reader
        self._refusal = refusal
        self._identity = identity
        self._shared_state = shared_state
        self._wait_seconds = max(0.0, wait_seconds)
        self._sleep = sleep
        self._lock = threading.Lock()
        self._halted = False

    def round_ended(self) -> None:
        """Hook kept for worker lifecycle symmetry."""

    def _record_halt_state(self, halted: bool) -> None:
        with self._lock:
            first = halted and not self._halted
            self._halted = halted
        if self._shared_state is not None:
            GLOBAL_METRICS.set_gauge(
                CONST_SERVICE_METRIC_HALTED,
                1.0 if halted else 0.0,
                labels={"installation": self._shared_state.installation},
            )
        if first:
            GLOBAL_METRICS.increment_counter(
                CONST_SERVICE_METRIC_IDENTITY_REFUSED, labels={"identity": self._identity}
            )

    def halted(self) -> bool:
        """Whether GitHub refused the identity, so no round starts again."""
        if self._shared_state is not None:
            try:
                hold = self._shared_state.round_hold()
            except SharedStateUnavailableError:
                with self._lock:
                    return self._halted
            is_halted = hold == "halt"
            self._record_halt_state(is_halted)
            return is_halted
        with self._lock:
            return self._halted

    def _halt(self, exc: Exception, repo: str) -> None:
        """Stop every round for good, record the halt in `SharedState`, and report once."""
        with self._lock:
            first = not self._halted
            self._halted = True
        if self._shared_state is not None:
            halt = {
                "identity": self._identity,
                "repo": repo,
                "kind": type(exc).__name__,
                "at": self._clock().isoformat(),
            }
            self._shared_state.halt(json.dumps(halt))
            GLOBAL_METRICS.set_gauge(
                CONST_SERVICE_METRIC_HALTED,
                1.0,
                labels={"installation": self._shared_state.installation},
            )
        if first:
            logger.error(
                MESSAGES.serve.identity_refused.format(
                    identity=self._identity, repo=repo, kind=type(exc).__name__, error=exc
                ),
                extra={"repo": repo, "identity": self._identity},
            )
            GLOBAL_METRICS.increment_counter(
                CONST_SERVICE_METRIC_IDENTITY_REFUSED, labels={"identity": self._identity}
            )

    def after(self, exc: Exception, repo: str) -> None:
        """Record a halt or a GraphQL hold in `SharedState` from the error of `repo`'s round."""
        try:
            if self._refusal(exc):
                self._halt(exc, repo)
                return
            until = self._reader(exc)
            fresh = (
                until
                if (
                    until is not None
                    and self._shared_state is not None
                    and self._shared_state.hold_graphql(until)
                )
                else None
            )
        except Exception as failure:  # noqa: BLE001
            unread = MESSAGES.serve.rounds_pause_unread.format(
                repo=repo, kind=type(failure).__name__, error=failure
            )
            logger.warning(unread, extra={"repo": repo})
            return
        if fresh is not None:
            shown = fresh.astimezone(UTC).isoformat(timespec="seconds")
            logger.info(
                MESSAGES.serve.rounds_paused.format(until=shown, repo=repo), extra={"repo": repo}
            )

    def _read_round_hold_with_wait(self, stop_event: threading.Event | None) -> str | None:
        """Read `round_hold`, retrying up to `self._wait_seconds` when Valkey is unreachable."""
        if self._shared_state is None:
            return None
        waited = 0.0
        while True:
            try:
                hold = self._shared_state.round_hold()
            except SharedStateUnavailableError as exc:
                if exc.details.get("key") == SENTINEL_KEY:
                    GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_SENTINEL_MISSING, 1.0)
                    raise
                if waited >= self._wait_seconds or (stop_event is not None and stop_event.is_set()):
                    raise
                step = min(
                    CONST_SERVICE_SHARED_STATE_WAIT_SLICE_SECONDS,
                    max(0.0, self._wait_seconds - waited),
                )
                if step <= 0.0:
                    raise
                if self._sleep is not None:
                    self._sleep(step)
                else:
                    clock.sleep(step)
                waited += step
            else:
                GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_SENTINEL_MISSING, 0.0)
                return hold

    def before_round(self, stop_event: threading.Event | None = None) -> str | None:
        """Verify shared state before a round runs: return `halt`, `graphql`, or None.

        Raises `SharedStateUnavailableError` (exit 75) when `valkey-roadmap` does not answer
        within `wait_seconds` or holds no sentinel. Measures and logs clock skew on success.
        """
        if self._shared_state is None:
            with self._lock:
                return "halt" if self._halted else None
        hold = self._read_round_hold_with_wait(stop_event)
        self._record_halt_state(hold == "halt")
        skew = self._shared_state.clock_skew()
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_CLOCK_SKEW_SECONDS, abs(skew))
        logger.info("Shared state clock skew: %.3fs", skew)
        return hold

    def holds(self) -> bool:
        """Whether a known hold (`halt` or `graphql`) prevents a round from starting.

        Returns False on `SharedStateUnavailableError` so the worker enters `before_round` to
        perform the bounded wait and fail closed with exit status 75.
        """
        if self._shared_state is None:
            with self._lock:
                return self._halted
        try:
            hold = self._shared_state.round_hold()
        except SharedStateUnavailableError as exc:
            if exc.details.get("key") == SENTINEL_KEY:
                GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_SENTINEL_MISSING, 1.0)
            return False
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_SENTINEL_MISSING, 0.0)
        self._record_halt_state(hold == "halt")
        return hold is not None


def _repo_span_attributes(repo: str) -> dict[str, str]:
    """The OpenTelemetry VCS attributes of a span of `repo`, and none when `repo` is no
    `owner/name` (#4576)."""
    ref = repo_ref_or_none(repo)
    return {} if ref is None else ref.span_attributes


class RepoWorker:
    """Dedicated daemon worker thread running one lane of one repository: a single-concurrency
    queue whose triggers coalesce into the lane's next round (#1532)."""

    def __init__(
        self,
        repo: str,
        lane: str,
        job_func: LaneJob,
        clock: Callable[[], datetime],
        pause: RoundPause | None = None,
        configured: Collection[RepoRef] | None = None,
        *,
        bypass_shared_state: bool = False,
    ) -> None:
        self.repo = repo
        self.lane = lane
        # The `repo` label is the key of `repo` when `configured` holds it, else `other` (#4576).
        self._labels = {"repo": metric_repo_value(repo, configured), "lane": lane}
        self.job_func = job_func
        self.clock = clock
        self.pause = pause or RoundPause(clock)
        self._bypass_shared_state = bypass_shared_state
        self._cond = threading.Condition()
        self._stop_event = threading.Event()
        self._is_active = False
        self._pending_counts: dict[tuple[str, str, str], int] = {}
        self._pending_subjects: set[int] = set()
        self._pending_left: set[int] = set()
        self._pending_scoped: deque[Callable[[], None]] = deque()
        self._first_at: datetime | None = None
        self._last_at: datetime | None = None
        self._thread: threading.Thread | None = None
        self._error: Exception | None = None
        self.last_error: Exception | None = None
        self._last_round: WorkerRound | None = None

    @property
    def pending_triggers(self) -> int:
        """The total number of triggers currently pending in this worker's queue (#1395)."""
        with self._cond:
            return sum(self._pending_counts.values()) + len(self._pending_scoped)

    @property
    def last_round(self) -> WorkerRound | None:
        """The last completed round's start, end, and result, or None if no round has run (#1395)."""
        with self._cond:
            return self._last_round

    def start(self) -> None:
        """Start the daemon worker thread. The job start of the lane is the time the worker
        starts until its first job starts, so a lane of a new pod that starts no job has a series
        (#2505)."""
        GLOBAL_METRICS.set_gauge(
            CONST_SERVICE_METRIC_JOB_START_TIMESTAMP, self.clock().timestamp(), labels=self._labels
        )
        self._thread = threading.Thread(
            target=self._run,
            name=f"service-worker-{self.repo}-{self.lane}",
            daemon=True,
        )
        self._thread.start()

    def enqueue(self, source: str, event: str, action: str, subject: int | None = None) -> None:
        """Enqueue an incoming trigger event, coalescing into the pending batch. A `subject`, the
        number of the issue that the event is about, joins the subjects of the batch (#5553). The
        subject of an event that says that its issue left the repository also joins the numbers
        that the batch names as left (#7337)."""
        key = (source, event, action)
        now = self.clock()
        with self._cond:
            if not self._pending_counts:
                self._first_at = now
            self._last_at = now
            self._pending_counts[key] = self._pending_counts.get(key, 0) + 1
            if subject is not None:
                self._pending_subjects.add(subject)
                if issue_left(event, action):
                    self._pending_left.add(subject)
            GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_QUEUE_DEPTH, 1.0, labels=self._labels)
            self._cond.notify()

    def enqueue_scoped(self, scoped_func: Callable[[], None]) -> None:
        """Enqueue a scoped update task, running sequentially with the lane's rounds."""
        with self._cond:
            self._pending_scoped.append(scoped_func)
            GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_QUEUE_DEPTH, 1.0, labels=self._labels)
            self._cond.notify()

    def is_alive(self) -> bool:
        """Return True if the underlying worker thread is alive and healthy."""
        return self._thread is not None and self._thread.is_alive() and self._error is None

    def is_active(self) -> bool:
        """Return True if a job is currently executing."""
        with self._cond:
            return self._is_active

    def stop(self) -> None:
        """Signal worker thread to stop."""
        self._stop_event.set()
        with self._cond:
            self._cond.notify_all()

    def join(self, timeout: float) -> bool:
        """Wait up to `timeout` seconds for the worker thread to end; whether it has."""
        if self._thread is not None:
            self._thread.join(timeout)
        return self._thread is None or not self._thread.is_alive()

    def wait_active(self, timeout: float) -> bool:
        """Wait until the active job completes and the pending queue drains, or timeout expires;
        a batch the pause holds is not waited for."""
        deadline = time.perf_counter() + timeout
        with self._cond:
            while self._is_active or self._has_runnable_batch():
                remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    break
                self._cond.wait(timeout=min(remaining, 0.05))
            return not self._is_active and not self._has_runnable_batch()

    def _has_runnable_batch(self) -> bool:
        """Whether events or scoped tasks are pending and the pause lets a round start; the caller
        holds the condition."""
        has_work = bool(self._pending_scoped) or bool(self._pending_counts)
        if not has_work:
            return False
        if self._bypass_shared_state:
            return True
        return not self.pause.holds()

    def _wait_for_next_batch(
        self,
    ) -> (
        tuple[dict[tuple[str, str, str], int], datetime, datetime, frozenset[int], frozenset[int]]
        | Callable[[], None]
        | None
    ):
        """Wait for pending events or scoped tasks the pause lets run and pop them. Once the
        worker is told to stop, it pops nothing, so no new round starts: the next pod's first
        poll reads the changes that the pending triggers were for (#4485)."""
        with self._cond:
            while not self._has_runnable_batch() and not self._stop_event.is_set():
                self._cond.wait(timeout=0.2)
            if self._stop_event.is_set() or not self._has_runnable_batch():
                return None
            if self._pending_scoped:
                scoped = self._pending_scoped.popleft()
                self._is_active = True
                remaining = len(self._pending_scoped) + len(self._pending_counts)
                GLOBAL_METRICS.set_gauge(
                    CONST_SERVICE_METRIC_QUEUE_DEPTH, 1.0 if remaining else 0.0, labels=self._labels
                )
                return scoped
            counts = dict(self._pending_counts)
            subjects = frozenset(self._pending_subjects)
            left = frozenset(self._pending_left)
            first_at = self._first_at or self.clock()
            last_at = self._last_at or self.clock()
            self._pending_counts.clear()
            self._pending_subjects.clear()
            self._pending_left.clear()
            self._first_at = None
            self._last_at = None
            self._is_active = True
            remaining = len(self._pending_scoped)
            GLOBAL_METRICS.set_gauge(
                CONST_SERVICE_METRIC_QUEUE_DEPTH, 1.0 if remaining else 0.0, labels=self._labels
            )
            return counts, first_at, last_at, subjects, left

    def _count_round_failure(self) -> None:
        """Count a round whose job raised an error before its rows ran, with its repository and
        lane (#3666). The stop of the Service never reaches it: it ends the round in `_end_in_stop`."""
        GLOBAL_METRICS.increment_counter(CONST_SERVICE_METRIC_ROUND_FAILURES, labels=self._labels)

    def _end_in_stop(self) -> str:
        """Log the end of a round that the stop of the Service ends, and give its result. Such a
        round is no error: it logs one info line and holds no round (#3493)."""
        logger.info(
            MESSAGES.serve.round_stopped.format(repo=self.repo),
            extra={**self._labels, "result": "stopped"},
        )
        return "stopped"

    def _execute_scoped(self, scoped_func: Callable[[], None]) -> None:
        """Execute a scoped update task in the scope of its repository, so each record it writes
        names the repository (#4576)."""
        with repo_scope(self.repo):
            self._execute_scoped_round(scoped_func)

    def _execute_scoped_round(self, scoped_func: Callable[[], None]) -> None:
        """Execute a scoped update task and record Prometheus metrics and execution duration."""
        start_time = time.perf_counter()
        start_dt = self.clock()
        start_epoch = start_dt.timestamp()
        GLOBAL_METRICS.set_gauge(
            CONST_SERVICE_METRIC_JOB_START_TIMESTAMP, start_epoch, labels=self._labels
        )
        result = "success"
        tracer = get_tracer()
        with tracer.span(
            f"service.scoped {self.repo}",
            kind="internal",
            attributes={
                **_repo_span_attributes(self.repo),
                "service.lane": self.lane,
            },
        ) as span:
            try:
                if not self._bypass_shared_state and (
                    self.pause.before_round(self._stop_event) is not None
                ):
                    result = "held"
                else:
                    # A scoped update runs only for a webhook delivery (#6012).
                    with request_scope(repo=self.repo, row=CONST_SERVICE_SOURCE_WEBHOOK):
                        scoped_func()
                    self.last_error = None
            except Exception as exc:
                self.last_error = exc
                if ended_by_stop(exc):
                    result = self._end_in_stop()
                else:
                    # A shared-state outage holds the round: it is no failed round of its job
                    # (#10638).
                    is_held = isinstance(exc, SharedStateUnavailableError)
                    result = "held" if is_held else "error"
                    if not is_held:
                        self._count_round_failure()
                    span.set_status("ERROR", str(exc)[:256])
                    span.set_attribute("error", True)
                    span.set_attribute("error.message", str(exc)[:256])
                    is_config_only = isinstance(exc, ConfigurationError) or (
                        isinstance(exc, RoadmapRunError) and exc.is_configuration_only
                    )
                    # A configuration fault has no traceback: the message names the setting (TRY400).
                    logger.error(  # noqa: TRY400
                        "Service scoped update failed for %s: %s",
                        self.repo,
                        exc,
                        extra={**self._labels, "result": "error"},
                        exc_info=True if not is_config_only else None,
                    )
                    if not isinstance(exc, SharedStateUnavailableError):
                        self.pause.after(exc, self.repo)
            finally:
                span.set_attribute("service.result", result)
                duration = time.perf_counter() - start_time
                GLOBAL_METRICS.increment_counter(
                    CONST_SERVICE_METRIC_JOB_SECONDS, value=duration, labels=self._labels
                )
                self.pause.round_ended()
                end_dt = self.clock()
                try:
                    tracer.flush()
                finally:
                    with self._cond:
                        self._last_round = WorkerRound(start=start_dt, end=end_dt, result=result)
                        self._is_active = False
                        self._cond.notify_all()

    def _execute_batch(self, batch: TriggerBatch) -> None:
        """Execute a batch of triggers in the scope of its repository, so each record it writes
        names the repository (#4576)."""
        with repo_scope(self.repo):
            self._execute_batch_round(batch)

    def _execute_batch_round(self, batch: TriggerBatch) -> None:
        """Execute the job function and record Prometheus metrics and execution duration."""
        start_time = time.perf_counter()
        start_dt = self.clock()
        start_epoch = start_dt.timestamp()
        GLOBAL_METRICS.set_gauge(
            CONST_SERVICE_METRIC_JOB_START_TIMESTAMP, start_epoch, labels=self._labels
        )
        result = "success"
        tracer = get_tracer()
        with tracer.span(
            f"service.job {self.repo}",
            kind="internal",
            attributes={
                **_repo_span_attributes(self.repo),
                "service.lane": self.lane,
                "service.triggers": sum(batch.counts.values()),
                "service.trigger_types": len(batch.counts),
            },
        ) as span:
            try:
                if not self._bypass_shared_state and (
                    self.pause.before_round(self._stop_event) is not None
                ):
                    result = "held"
                else:
                    is_poll = CONST_SERVICE_SOURCE_POLL in {key[0] for key in batch.counts}
                    with (
                        request_scope(repo=self.repo, row=round_loop(batch.counts)),
                        service_poll_context(active=is_poll, now_fn=self.clock),
                    ):
                        self.job_func(batch)
                    self.last_error = None
            except Exception as exc:
                self.last_error = exc
                if ended_by_stop(exc):
                    result = self._end_in_stop()
                else:
                    # A shared-state outage holds the round: it is no failed round of its job
                    # (#10638).
                    is_held = isinstance(exc, SharedStateUnavailableError)
                    result = "held" if is_held else "error"
                    if not is_held:
                        self._count_round_failure()
                    span.set_status("ERROR", str(exc)[:256])
                    span.set_attribute("error", True)
                    span.set_attribute("error.message", str(exc)[:256])
                    is_config_only = isinstance(exc, ConfigurationError) or (
                        isinstance(exc, RoadmapRunError) and exc.is_configuration_only
                    )
                    is_network = isinstance(exc, GitNetworkError) or (
                        isinstance(exc, RoadmapRunError) and exc.is_network_only
                    )
                    if is_network:
                        span.set_attribute("error.class", "network")
                        # A network failure that stayed after the retries is handled: a warning
                        # with no traceback, and the next round tries again (#10637).
                        logger.warning(
                            "Service job execution failed for %s: %s",
                            self.repo,
                            exc,
                            extra={
                                **self._labels,
                                "result": "error",
                                "error_class": "network",
                                "severity": "handled",
                            },
                        )
                    else:
                        # A configuration fault has no traceback: the message names the setting
                        # (TRY400).
                        logger.error(  # noqa: TRY400
                            "Service job execution failed for %s: %s",
                            self.repo,
                            exc,
                            extra={**self._labels, "result": "error"},
                            exc_info=True if not is_config_only else None,
                        )
                    if not isinstance(exc, SharedStateUnavailableError):
                        self.pause.after(exc, self.repo)
            finally:
                span.set_attribute("service.result", result)
                duration = time.perf_counter() - start_time
                GLOBAL_METRICS.increment_counter(
                    CONST_SERVICE_METRIC_JOB_SECONDS, value=duration, labels=self._labels
                )
                self.pause.round_ended()
                end_dt = self.clock()
                try:
                    # The Service is one long process, and the exit hook sends the OTLP counters
                    # only when the pod stops. So each batch sends what it recorded, such as its
                    # AI requests, before its worker is idle (#1629).
                    tracer.flush()
                finally:
                    with self._cond:
                        self._last_round = WorkerRound(start=start_dt, end=end_dt, result=result)
                        self._is_active = False
                        self._cond.notify_all()

    def _run(self) -> None:
        """Main loop of daemon worker thread."""
        try:
            while True:
                work = self._wait_for_next_batch()
                if work is None:
                    if self._stop_event.is_set():
                        break
                    continue
                if callable(work):
                    self._execute_scoped(work)
                    continue
                counts, first_at, last_at, subjects, left = work
                batch = TriggerBatch(
                    repo=self.repo,
                    counts=counts,
                    first_at=first_at,
                    last_at=last_at,
                    subjects=subjects,
                    left=left,
                )
                self._execute_batch(batch)
        except Exception as exc:
            self._error = exc
            logger.error(
                "Service worker thread crashed for %s: %s",
                self.repo,
                exc,
                extra=self._labels,
                exc_info=True,
            )


class LaneWaker:
    """The way for a round of one lane to wake other lanes of its repository: the Service binds
    the enqueue of its manager, and a round gives the lanes and the internal key to wake. A waker
    with no enqueue wakes nothing, as in a run of the command line (#9817)."""

    def __init__(self) -> None:
        self._enqueue: Callable[..., bool] | None = None

    def bind(self, enqueue: Callable[..., bool]) -> None:
        """Take `enqueue`, the `enqueue_trigger` of the manager."""
        self._enqueue = enqueue

    def wake(self, repo: str, key: tuple[str, str, str], lanes: Iterable[str]) -> None:
        """Enqueue `key` on each of `lanes` of `repo`."""
        enqueue = self._enqueue
        if enqueue is None:
            return
        for lane in lanes:
            enqueue(repo, *key, lane=lane)


class IdleRepos:
    """Which repositories have no open work, by the last round of a lane (#3672). A webhook
    clears the state of its repository, so its update starts at once."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._idle: set[str] = set()

    def update(self, repo: str, idle: bool) -> None:
        with self._lock:
            if idle:
                self._idle.add(repo)
            else:
                self._idle.discard(repo)

    def is_idle(self, repo: str) -> bool:
        with self._lock:
            return repo in self._idle

    def clear(self, repo: str) -> None:
        with self._lock:
            self._idle.discard(repo)


class ServiceManager:
    """Coordinates the background workers, one per lane of each repository, the polling loop,
    and the lifecycle. Every trigger goes to each lane of its repository, so a round in one lane
    never waits for another lane's (#1532, #5553). With a `state_dir`, the halt and the budget window
    are kept there, and a restart reads them back (#2474). A stop waits up to `drain_seconds` for
    the rounds in flight, then up to `cut_seconds` once the budget refuses their requests
    (#4485).

    The rows are the state files, the workers and the poll. With a `rows_lease`, the manager runs
    the rows only while it holds that Kubernetes Lease, so two pods of a surge release do not run
    a row at the same time (#6058). It reports ready before it takes the Lease, when its start gate
    opens (`start`, #9468), and the queue of each lane keeps the deliveries until it takes the
    Lease. Then it reads the state files, runs `read_row_state`
    for the state that the jobs keep, and starts the workers and the poll. When it cannot renew
    the Lease, it stops the rows and reports unhealthy. At the end of the stop, it gives the
    Lease back. With no `rows_lease`, the manager is the one process, and it reads the state files
    when it is made. With a `job_probe`, the manager runs it when it starts the rows and every
    hour, and it sets the gauge of the refused Job creates (#9493)."""

    def __init__(
        self,
        config: ServiceConfig,
        webhook_secret: str | None = None,
        jobs: Mapping[str, LaneJob] | None = None,
        clock: Callable[[], datetime] | None = None,
        sleep_func: Callable[[float], Coroutine[Any, Any, None]] = asyncio.sleep,
        pause_until: PauseReader = no_round_pause,
        identity_refused: IdentityReader = no_identity_refusal,
        state_dir: Path | None = None,
        drain_seconds: float = CONST_SERVICE_STOP_DRAIN_SECONDS,
        cut_seconds: float = CONST_SERVICE_STOP_CUT_SECONDS,
        idle: IdleRepos | None = None,
        rows_lease: LeaseHolder | None = None,
        read_row_state: Callable[[], None] | None = None,
        *,
        shared_state: SharedState | None = None,
        windows: RequestWindows | None = None,
        delivery_marks: DeliveryMarks | None = None,
        valkey_free_lanes: Collection[str] = (CONST_SERVICE_LANE_IMPLEMENT_DEADLINE,),
        shared_state_wait_seconds: float = CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
        shared_state_sleep: Callable[[float], None] | None = None,
        start_gate_seconds: float = CONST_SERVICE_START_GATE_RETRY_SECONDS,
        job_probe: Callable[[], object] | None = None,
    ) -> None:
        self.config = config
        self.idle = idle or IdleRepos()
        self._last_poll: dict[str, datetime] = {}
        self._drain_seconds = drain_seconds
        self._cut_seconds = cut_seconds
        self.webhook_secret = webhook_secret or ""
        self.jobs = dict(jobs or {})
        network.set_model_call_limit(
            config.model_call_concurrency,
            config.model_call_concurrency_hosted,
            timeout_seconds=config.model_call_slot_timeout_seconds,
        )
        self.clock = clock or (lambda: datetime.now(UTC))
        self.sleep_func = sleep_func
        from devops_cli.config.settings import load_settings

        active_settings = load_settings()
        self.managed_repos: set[str] = set(config.repos) | {
            r.repo for r in active_settings.infra.repos
        }
        self.state_dir: Path | None = state_dir
        self.bot_login: str | None = config.github_app.bot_login
        self.owner_installation_ids: dict[str, int] = dict(config.github_app.installation_ids)
        self.configured_installation_ids: frozenset[int] = frozenset(
            self.owner_installation_ids.values()
        )
        self.shared_state, self.windows, self.delivery_cache = self._init_shared_state(
            shared_state=shared_state,
            windows=windows,
            delivery_marks=delivery_marks,
        )
        self.pause = RoundPause(
            self.clock,
            pause_until,
            identity_refused,
            identity=config.github_app.bot_login or "unknown",
            shared_state=self.shared_state,
            wait_seconds=shared_state_wait_seconds,
            sleep=shared_state_sleep,
        )
        # The repositories of `service.repos` as `RepoRef` values: each metric label reads its key
        # from this set, and any other repository counts under `other` (#4576).
        self.configured_repos: frozenset[RepoRef] = frozenset(
            ref for ref in map(repo_ref_or_none, config.repos) if ref is not None
        )
        free_lanes = frozenset(valkey_free_lanes)
        self._timers: set[threading.Timer] = set()
        self._timers_lock = threading.Lock()
        self.workers: dict[tuple[str, str], RepoWorker] = {
            (repo, lane): RepoWorker(
                repo,
                lane,
                job,
                self.clock,
                self.pause,
                configured=self.configured_repos,
                bypass_shared_state=lane in free_lanes,
            )
            for repo in config.repos
            for lane, job in self.jobs.items()
        }
        prime_service_counters(
            sorted(ref.key for ref in self.configured_repos),
            config.lanes,
            identity=config.github_app.bot_login or "unknown",
        )
        prime_state_gauges()
        # The catalogue loads every decision point, so it loads here, not at module import.
        from devops_cli.roadmap.decision_point import prime_decision_point_counters
        from devops_cli.roadmap.decision_registry import REGISTRY

        prime_decision_point_counters(REGISTRY)
        self._stop_event = threading.Event()
        self._ready = False
        self._draining = False
        self._tick_task: asyncio.Task[None] | None = None
        self.rows_lease = rows_lease
        self._read_row_state = read_row_state
        self._rows_task: asyncio.Task[None] | None = None
        self._rows_started = False
        self._start_gate_seconds = start_gate_seconds
        self._gate_task: asyncio.Task[None] | None = None
        self._job_probe = job_probe
        self.job_probe_task: asyncio.Task[None] | None = None
        if rows_lease is None:
            self._read_state()

    def _init_shared_state(
        self,
        *,
        shared_state: SharedState | None,
        windows: RequestWindows | None,
        delivery_marks: DeliveryMarks | None,
    ) -> tuple[SharedState | None, RequestWindows | None, DeliveryMarks]:
        """Resolve `SharedState`, `RequestWindows`, and `DeliveryMarks` from injected objects or
        `roadmap_state_tier()`."""
        if shared_state is not None or windows is not None or delivery_marks is not None:
            return shared_state, windows, delivery_marks or DeliveryMarks(None)
        tier = roadmap_state_tier()
        if tier is None:
            return None, None, DeliveryMarks(None)
        installation = str(next(iter(self.owner_installation_ids.values()), "default"))
        limits = RequestLimits(
            per_hour=self.config.github_requests_per_hour,
            content_per_minute=self.config.github_content_requests_per_minute,
            content_per_hour=self.config.github_content_requests_per_hour,
        )
        return (
            SharedState(tier.client, installation, clock=lambda: self.clock().timestamp()),
            RequestWindows(tier.client, installation, limits),
            DeliveryMarks(tier),
        )

    def _read_state(self) -> None:
        """Read the state of the jobs (the halt and request windows live in `valkey-roadmap`)."""
        if self._read_row_state is not None:
            self._read_row_state()

    async def start(self) -> None:
        """Start the rows, and report ready when the start gate opens. With no Lease, start the
        rows and report ready at once. With a Lease, start the rows when this pod takes the Lease
        (#6058). Readiness does not wait for the Lease, so the new pod of a surge release gets the
        webhooks and the old pod can stop. With a Lease and a store, report ready only after
        `EXISTS roadmap:v1:sentinel` gives 1 or this pod holds the Lease (#9468, ADR 0068). So a
        new pod that reads no sentinel keeps the old pod, which holds the Lease and its rounds.
        The gate opens one time only, so a later loss of the store does not make the pod unready
        (ADR 0047). With a Lease and no store, report ready at once."""
        if self.config.preview:
            self._ready = True
            return
        if self.rows_lease is None:
            self._ready = True
            self._start_rows()
            return
        self._rows_task = asyncio.create_task(
            self._hold_rows(self.rows_lease), name="service-rows-lease"
        )
        if self.shared_state is None:
            self._ready = True
            return
        self._gate_task = asyncio.create_task(
            self._open_start_gate(self.shared_state, self.rows_lease), name="service-start-gate"
        )

    async def _open_start_gate(self, state: SharedState, lease: LeaseHolder) -> None:
        """Report ready when this pod holds the Lease or the store holds the sentinel. Until then,
        read the sentinel again each `start_gate_seconds`, and log each new reason to wait."""
        reason = ""
        while not self._stop_event.is_set():
            if lease.held:
                self._open_gate(MESSAGES.serve.start_gate_opened_by_lease.format(lease=lease.name))
                return
            try:
                await asyncio.to_thread(state.require_sentinel)
            except SharedStateUnavailableError as error:
                if str(error) != reason:
                    reason = str(error)
                    logger.warning(
                        MESSAGES.serve.start_gate_waits.format(lease=lease.name, error=error)
                    )
            except Exception:
                logger.exception(MESSAGES.serve.start_gate_failed)
                raise
            else:
                self._open_gate(MESSAGES.serve.start_gate_opened_by_sentinel)
                return
            await self.sleep_func(self._start_gate_seconds)

    def _open_gate(self, message: str) -> None:
        """Report ready, and log the one condition that opened the start gate."""
        self._ready = True
        logger.info(message)

    def _start_rows(self) -> None:
        """Start the worker threads and the polling loop."""
        if self.windows is not None:
            set_request_gate(self.windows.admit)
        if self._job_probe is not None:
            self.job_probe_task = asyncio.create_task(
                self._probe_loop(self._job_probe), name="service-job-probe"
            )
        for worker in self.workers.values():
            worker.start()
        self._tick_task = asyncio.create_task(self._tick_loop(), name="service-poll-tick")
        self._rows_started = True

    async def _probe_loop(self, probe: Callable[[], object]) -> None:
        """Run the probe of the Job creates when the rows start, before a worker starts, and then
        every `CONST_SERVICE_JOB_PROBE_SECONDS` until the stop (#9493). It runs in a thread, so a
        slow API server delays no row and no renewal of the Lease. It reads no round hold, so a
        round that fails closed does not stop it. A probe that cannot send its requests, or that
        raises any other error, logs the error with its trace and runs again an hour later: the
        task does not end for an error of one round."""
        while not self._stop_event.is_set():
            try:
                await asyncio.to_thread(probe)
            except Exception as error:
                logger.error(
                    MESSAGES.serve.job_probe_failed.format(
                        kind=type(error).__name__,
                        error=error,
                        seconds=f"{CONST_SERVICE_JOB_PROBE_SECONDS:g}",
                    ),
                    exc_info=True,
                )
            await self.sleep_func(CONST_SERVICE_JOB_PROBE_SECONDS)

    async def _read_state_for_rows(self, lease: LeaseHolder, keeper: asyncio.Task[None]) -> bool:
        """Read row state while renewing `lease`, retrying unexpected errors at `lease.timing.retry` (#9602)."""
        while not keeper.done() and not self._stop_event.is_set():
            try:
                # The read removes the clone of each retired lane. On the volume of a cluster, which
                # is NFS, that is one call for each file, and it takes tens of seconds: on the loop it
                # would fail the probes and the kubelet would restart the pod (#9422).
                await asyncio.to_thread(self._read_state)
                return not keeper.done()
            except DevOpsCLIError as error:
                logger.error(
                    MESSAGES.serve.rows_start_failed.format(
                        lease=lease.name, kind=type(error).__name__, error=error
                    ),
                    exc_info=True,
                )
                return False
            except Exception as error:
                logger.error(
                    MESSAGES.serve.rows_read_failed.format(
                        lease=lease.name,
                        kind=type(error).__name__,
                        error=error,
                        seconds=f"{lease.timing.retry:g}",
                    ),
                    exc_info=True,
                )
            await self.sleep_func(lease.timing.retry)
        return False

    async def _hold_rows(self, lease: LeaseHolder) -> None:
        """Wait for the Lease, renew it while reading row state and retrying unexpected read
        errors (#9602), start the rows, and renew the Lease until the stop or a loss. The task
        ends when a DevOpsCLIError stops the read or the Lease is lost, and /healthz then reports
        unhealthy."""
        await lease.acquire()
        if self._stop_event.is_set():
            return
        keeper: asyncio.Task[None] = asyncio.create_task(
            lease.keep(), name="service-rows-lease-keep"
        )
        lease_lost = False
        try:
            if await self._read_state_for_rows(lease, keeper) and not self._stop_event.is_set():
                self._start_rows()
                await keeper
            lease_lost = keeper.done()
        finally:
            if not keeper.done():
                keeper.cancel()
                with suppress(asyncio.CancelledError):
                    await keeper
        if lease_lost:
            await keeper
            logger.error(
                MESSAGES.serve.rows_lease_lost.format(
                    lease=lease.name, seconds=f"{lease.timing.renew_deadline:g}"
                )
            )
            self._stop_rows()

    def _stop_rows(self) -> None:
        """Stop the rows at once, after a loss of the Lease: no round starts, and each round in
        flight ends at its next GitHub request."""
        self._stop_event.set()
        self._cancel_timers()
        if self.windows is not None:
            self.windows.cut()
        for worker in self.workers.values():
            worker.stop()
        if self._tick_task is not None:
            self._tick_task.cancel()
        if self.job_probe_task is not None:
            self.job_probe_task.cancel()

    def _poll_or_log(self) -> None:
        """Run one poll tick and log any unexpected error with traceback instead of ending the loop (#9602)."""
        try:
            self._poll()
        except Exception as error:
            logger.error(
                MESSAGES.serve.poll_failed.format(
                    seconds=f"{self.poll_interval():g}",
                    kind=type(error).__name__,
                    error=error,
                ),
                exc_info=True,
            )

    async def _tick_loop(self) -> None:
        """Polling tick loop advancing time and scheduling periodic repository syncs.
        Reads the stop event first and catches unexpected poll errors so the loop keeps running (#9602)."""
        while not self._stop_event.is_set():
            self._poll_or_log()
            await self.sleep_func(self.poll_interval())

    def poll_interval(self) -> float:
        """Seconds to the next poll: the configured interval."""
        return float(self.config.poll_interval_seconds)

    def poll_interval_for(self, repo: str) -> float:
        """Seconds between the polls of `repo`: the idle interval when its last round found no
        open work, else the configured one (#3672)."""
        if self.idle.is_idle(repo):
            return float(self.config.poll_interval_idle_seconds)
        return float(self.config.poll_interval_seconds)

    def _poll(self) -> None:
        """Enqueue a poll trigger on every lane of every repository that its interval is due,
        counted once per repository. A repository with no open work waits for its longer idle
        interval (#3672)."""
        now = self.clock()
        paused_until = read_maintenance_pause(now=now)
        if paused_until is not None:
            logger.info(
                "Service maintenance pause active until %s; holding new runner Jobs.",
                format_utc_iso(paused_until),
            )
        for repo in self.managed_repos:
            interval = self.poll_interval_for(repo)
            last = self._last_poll.get(repo)
            if last is not None and (now - last).total_seconds() < interval:
                continue
            self._last_poll[repo] = now
            self.enqueue_trigger(repo, CONST_SERVICE_SOURCE_POLL, "", "")
            GLOBAL_METRICS.increment_counter(
                CONST_SERVICE_METRIC_TRIGGERS,
                labels={
                    "repo": metric_repo_value(repo, self.configured_repos),
                    "source": CONST_SERVICE_SOURCE_POLL,
                },
            )

    def enqueue_trigger(
        self,
        repo: str,
        source: str,
        event: str,
        action: str,
        *,
        lane: str | None = None,
        subject: int | None = None,
    ) -> bool:
        """Enqueue a trigger on every lane of the repository, or on `lane` alone; False for an
        unmanaged repository or an unknown lane. `subject` is the number of the issue that the
        event is about, which the batch of the lane keeps (#5553)."""
        if repo not in self.config.repos or (lane is not None and lane not in self.jobs):
            return False
        if source != CONST_SERVICE_SOURCE_POLL:
            # A webhook starts the update at once and ends the idle state (#3672).
            self.idle.clear(repo)
        for name in self.jobs if lane is None else (lane,):
            self.workers[(repo, name)].enqueue(
                source=source, event=event, action=action, subject=subject
            )
        return True

    def enqueue_trigger_after(
        self,
        delay: float,
        repo: str,
        source: str,
        event: str,
        action: str,
        *,
        lane: str | None = None,
        subject: int | None = None,
    ) -> bool:
        """Enqueue a trigger as `enqueue_trigger` does, once `delay` seconds passed; False for an
        unmanaged repository, an unknown lane or a stopped Service. A timer that did not end when
        the Service stops is cancelled, and the poll of the lane finds the work later (#9817)."""
        if (
            repo not in self.config.repos
            or (lane is not None and lane not in self.jobs)
            or self._stop_event.is_set()
        ):
            return False

        def fire() -> None:
            with self._timers_lock:
                self._timers.discard(timer)
            if not self._stop_event.is_set():
                self.enqueue_trigger(repo, source, event, action, lane=lane, subject=subject)

        timer = threading.Timer(delay, fire)
        timer.daemon = True
        with self._timers_lock:
            self._timers.add(timer)
        timer.start()
        return True

    def pending_timers(self) -> tuple[threading.Timer, ...]:
        """The timers of `enqueue_trigger_after` that did not end."""
        with self._timers_lock:
            return tuple(self._timers)

    def _cancel_timers(self) -> None:
        """Cancel every timer of `enqueue_trigger_after` that did not end."""
        with self._timers_lock:
            timers, self._timers = tuple(self._timers), set()
        for timer in timers:
            timer.cancel()

    def enqueue_scoped(self, repo: str, lane: str, scoped_func: Callable[[], None]) -> bool:
        """Enqueue a scoped update task on the specified lane worker of the repository; False for
        an unmanaged repository or unknown lane."""
        if repo not in self.config.repos:
            return False
        worker = self.workers.get((repo, lane))
        if worker is None:
            return False
        worker.enqueue_scoped(scoped_func)
        return True

    def lane_statuses(self, repo: str | None = None) -> list[LaneStatus]:
        """Return the current execution status of each lane, for `repo` or for every configured
        repository and lane (#1395)."""
        repos = [repo] if repo is not None else list(self.config.repos)
        statuses: list[LaneStatus] = []
        for r in repos:
            for lane in self.jobs:
                worker = self.workers.get((r, lane))
                if worker is not None:
                    statuses.append(
                        LaneStatus(
                            repo=r,
                            lane=lane,
                            active=worker.is_active(),
                            pending_triggers=worker.pending_triggers,
                            last_round=worker.last_round,
                        )
                    )
        return statuses

    def is_ready(self) -> bool:
        """Return True when service startup is complete and service is not draining."""
        return self._ready and not self._draining and not self._stop_event.is_set()

    def is_draining(self) -> bool:
        """Return True during shutdown drain."""
        return self._draining

    def is_healthy(self) -> bool:
        """Return True when all worker threads and the polling loop are operating normally, or
        while the pod waits for the Lease of the rows. The task of the Lease ends only when the
        rows cannot start or the Lease is lost. The start gate ends with the pod unready only
        after an error that is not a refusal of the store (#9468)."""
        if self._stop_event.is_set():
            return False
        if self._rows_task is not None and self._rows_task.done():
            return False
        if self._gate_task is not None and self._gate_task.done() and not self._ready:
            return False
        if not self._rows_started:
            return True
        for worker in self.workers.values():
            if not worker.is_alive():
                return False
        if self._tick_task is not None and self._tick_task.done():
            return False
        return True

    async def drain_and_stop(self) -> bool:
        """Stop the Service in two bounded phases, and return whether every worker stopped
        (#4485). First no worker starts a round, no round starts a row and no stage or refine
        row starts an item, and the rounds in flight get `drain_seconds` to end. A round that
        waits for the budget window ends at once, and the rounds that a pause holds do not run.
        Then the budget refuses every GitHub request, so a round still in flight ends at its next
        request through the stop path (#2753) within `cut_seconds`: it writes what it did and
        counts no failure.

        The waits run in a thread, so the event loop keeps renewing the Lease of the rows while
        the rounds end. When every worker stopped, the pod gives the Lease back, and the next pod
        takes it within one retry period. When a round is still in flight, the pod keeps the
        Lease, which ends after its duration (#6058)."""
        self._draining = True
        self._stop_event.set()
        self._cancel_timers()
        begin_service_stop()
        if self.windows is not None:
            self.windows.close()
        if self._tick_task is not None and not self._tick_task.done():
            self._tick_task.cancel()
            try:
                await self._tick_task
            except asyncio.CancelledError, Exception:  # noqa: BLE001, S110
                pass
        if self.job_probe_task is not None:
            self.job_probe_task.cancel()
            await asyncio.gather(self.job_probe_task, return_exceptions=True)

        for worker in self.workers.values():
            worker.stop()
        stopped = await asyncio.to_thread(self._join_workers, self._drain_seconds)
        if not stopped:
            active = sum(worker.is_alive() for worker in self.workers.values())
            logger.info(
                MESSAGES.serve.drain_cut.format(seconds=f"{self._drain_seconds:g}", active=active)
            )
            if self.windows is not None:
                self.windows.cut()
            stopped = await asyncio.to_thread(self._join_workers, self._cut_seconds)
        # A round that still runs keeps the cut gate, so it sends no request until the exit.
        if stopped:
            set_request_gate(None)
        await self._end_start_gate()
        await self._end_rows_lease(stopped)
        return stopped

    async def _end_start_gate(self) -> None:
        """Stop the reads of the start gate."""
        if self._gate_task is None:
            return
        self._gate_task.cancel()
        await asyncio.gather(self._gate_task, return_exceptions=True)

    async def _end_rows_lease(self, stopped: bool) -> None:
        """Stop the wait for the Lease or its renewal, and give the Lease back when `stopped`."""
        lease = self.rows_lease
        if self._rows_task is None or lease is None:
            return
        self._rows_task.cancel()
        await asyncio.gather(self._rows_task, return_exceptions=True)
        if stopped:
            await lease.release()
        elif lease.held:
            logger.warning(
                MESSAGES.serve.rows_lease_kept.format(
                    lease=lease.name, seconds=lease.timing.duration
                )
            )

    def _join_workers(self, seconds: float) -> bool:
        """Wait up to `seconds` in all for the worker threads to end; whether every one has."""
        deadline = time.perf_counter() + seconds
        stopped = True
        for worker in self.workers.values():
            stopped = worker.join(max(0.0, deadline - time.perf_counter())) and stopped
        return stopped


def _resolve_webhook_secret(settings: Settings, explicit_secret: str | None) -> str:
    """Resolve the GitHub App webhook secret."""
    if explicit_secret is not None:
        return explicit_secret
    return get_service_github_app_webhook_secret(settings) or ""


def _warn_missing_webhook_secret(webhook_secret: str) -> None:
    """Warn when no App webhook secret is configured."""
    if not webhook_secret:
        logger.warning(
            "No App webhook secret configured; incoming GitHub webhooks will be refused."
        )


def _append_trace_headers(response: Response, tracer: Any, start_time: float) -> Response:
    """Attach process timing and W3C distributed trace context headers to HTTP response."""
    process_time = time.perf_counter() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.4f}s"
    response.headers["X-DevOps-Version"] = __version__
    curr_trace = tracer.current_trace_id
    curr_span = tracer.current_span_id
    if curr_trace:
        response.headers["X-Trace-ID"] = curr_trace
        if curr_span:
            injected = inject_headers(TraceContext(trace_id=curr_trace, span_id=curr_span))
            if "traceparent" in injected:
                response.headers["traceparent"] = injected["traceparent"]
    return response


async def _service_headers_middleware(request: Request, call_next: Any) -> Any:
    """Attach process timing and trace context headers to the HTTP response."""
    start_time = time.perf_counter()
    response = await call_next(request)
    tracer = get_tracer()
    return _append_trace_headers(response, tracer, start_time)


def _service_telemetry_config(tracer_provider: TracerProvider | None = None) -> TelemetryConfig:
    """Configure FastAPI native OpenTelemetry telemetry with probe exclusions."""
    config: TelemetryConfig = {
        "exclude": lambda scope: scope.get("path") in CONST_SERVICE_PROBE_PATHS,
    }
    if tracer_provider is not None:
        config["tracer_provider"] = tracer_provider
    elif get_tracer().enabled:
        install_library_spans()
    return config


def rows_lease_of_pod(environ: Mapping[str, str] | None = None) -> LeaseHolder | None:
    """The Lease of the rows for this pod, or None outside a pod (#6058). The Deployment gives
    the pod name and the namespace through the downward API, in `POD_NAME` and `POD_NAMESPACE`:
    the pod name is the holder identity. With no pod name, the Service is the one process."""
    env = os.environ if environ is None else environ
    name, namespace = env.get(CONST_POD_NAME_ENV), env.get(CONST_POD_NAMESPACE_ENV)
    if not name or not namespace:
        logger.info(
            MESSAGES.serve.rows_without_lease.format(
                env=f"{CONST_POD_NAME_ENV} and {CONST_POD_NAMESPACE_ENV}"
            )
        )
        return None
    return LeaseHolder(CONST_SERVICE_ROWS_LEASE_NAME, namespace, name)


def start_metrics_server(host: str, port: int, registry: CollectorRegistry) -> WSGIServer:
    """Serve `registry` on `host` and `port` from a daemon thread of prometheus-client, and give
    back the server. The thread serves until the process exits, also after uvicorn closes its own
    socket on SIGTERM, so a scrape reads the counts of the drain (#4876). The process, garbage
    collector and platform collectors of prometheus-client join `registry` first, because they
    join only its default registry otherwise (#9227). The Service starts this server one time for
    each process, so each collector registers one time; a CLI process starts none."""
    ProcessCollector(registry=registry)
    GCCollector(registry=registry)
    PlatformCollector(registry=registry)
    server, _thread = start_http_server(port, addr=host, registry=registry)
    return server


def _prepare_service_startup(
    resolved_secret: str,
    check_grant: Callable[[], object] | None,
    *,
    preview: bool = False,
) -> None:
    """Disable `_created` counter series, emit startup warnings, verify optional grant callback,
    and silence HTTP client info logs."""
    disable_created_metrics()  # type: ignore[no-untyped-call]
    if preview:
        logger.info(
            "Starting roadmap Service in preview mode (GitHub writes and webhooks refused)."
        )
    else:
        _warn_missing_webhook_secret(resolved_secret)
        if check_grant is not None:
            check_grant()
    for http_logger_name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(http_logger_name).setLevel(logging.WARNING)


def create_service_app(
    jobs: Mapping[str, LaneJob] | None = None,
    settings: Settings | None = None,
    webhook_secret: str | None = None,
    clock: Callable[[], datetime] | None = None,
    sleep_func: Callable[[float], Coroutine[Any, Any, None]] | None = None,
    pause_until: PauseReader | None = None,
    identity_refused: IdentityReader | None = None,
    consumers: Sequence[WebhookConsumer] | None = None,
    state_dir: Path | None = None,
    idle: IdleRepos | None = None,
    rows_lease: LeaseHolder | None = None,
    read_row_state: Callable[[], None] | None = None,
    lanes: Mapping[str, LaneSpec] | None = None,
    tracer_provider: TracerProvider | None = None,
    metrics_host: str = DEFAULT_REST_HOST,
    metrics_port: int | None = None,
    start_metrics: Callable[[str, int, CollectorRegistry], object] = start_metrics_server,
    check_grant: Callable[[], object] | None = None,
    shared_state: SharedState | None = None,
    windows: RequestWindows | None = None,
    delivery_marks: DeliveryMarks | None = None,
    valkey_free_lanes: Collection[str] = (CONST_SERVICE_LANE_IMPLEMENT_DEADLINE,),
    shared_state_wait_seconds: float = CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
    shared_state_sleep: Callable[[float], None] | None = None,
    start_gate_seconds: float = CONST_SERVICE_START_GATE_RETRY_SECONDS,
    job_probe: Callable[[], object] | None = None,
    waker: LaneWaker | None = None,
    roadmap_reader: Any = None,
) -> FastAPI:
    """Construct production FastAPI service application. `jobs` is each lane's job, run by one
    worker per lane of each repository, the default logging job in one lane when none is given;
    `lanes` is the `LaneSpec` of each lane, kept on `app.state.lanes` beside the jobs (#3885);
    `pause_until` reads the time a failed round's error names, before which no lane of any
    repository starts a round; `identity_refused` reads whether that error says GitHub refused
    the Service's identity, which stops every round for good; `consumers` take the webhook
    events, the roadmap consumer when none are given; `state_dir` keeps the halt and the budget
    window across a restart, which then keeps the halt until a person removes its record.
    `rows_lease`, `read_row_state`, `start_gate_seconds` and `job_probe` go to `ServiceManager`
    (#6058, #9468, #9493). `waker` takes the enqueue of the manager, so a round of one lane can
    wake another (#9817).
    With a `metrics_port`, the start calls `start_metrics` to serve `GLOBAL_METRICS` on
    `metrics_host` and that port until the process exits, and the stop waits
    `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after the drain, so a scrape reads the counts of the
    drain after uvicorn closed its socket (#4876)."""
    active_settings = settings or load_settings()
    resolved_secret = _resolve_webhook_secret(active_settings, webhook_secret)
    service_clock = clock or (lambda: datetime.now(UTC))
    service_sleep = sleep_func or asyncio.sleep
    lane_jobs = jobs or {CONST_SERVICE_LANE_DEFAULT: default_service_job}
    pause_reader = pause_until or no_round_pause

    _prepare_service_startup(resolved_secret, check_grant, preview=active_settings.service.preview)

    manager = ServiceManager(
        config=active_settings.service,
        webhook_secret=resolved_secret,
        jobs=lane_jobs,
        clock=service_clock,
        sleep_func=service_sleep,
        pause_until=pause_reader,
        identity_refused=identity_refused or no_identity_refusal,
        state_dir=state_dir,
        idle=idle,
        rows_lease=rows_lease,
        read_row_state=read_row_state,
        shared_state=shared_state,
        windows=windows,
        delivery_marks=delivery_marks,
        valkey_free_lanes=valkey_free_lanes,
        shared_state_wait_seconds=shared_state_wait_seconds,
        shared_state_sleep=shared_state_sleep,
        start_gate_seconds=start_gate_seconds,
        job_probe=job_probe,
    )
    if waker is not None:
        waker.bind(manager.enqueue_trigger)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if metrics_port is not None:
            start_metrics(metrics_host, metrics_port, GLOBAL_METRICS.registry)
        await manager.start()
        try:
            yield
        finally:
            await manager.drain_and_stop()
            if metrics_port is not None:
                logger.info(
                    MESSAGES.serve.scrape_wait.format(
                        seconds=CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS, port=metrics_port
                    )
                )
                await service_sleep(CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS)

    app = FastAPI(
        title="Roadmap Service API",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=CONST_ROADMAP_API_OPENAPI_PATH,
        lifespan=lifespan,
        telemetry=_service_telemetry_config(tracer_provider),
    )
    app.state.service_manager = manager
    app.state.jobs = lane_jobs
    app.state.lanes = dict(lanes or {})
    app.state.pause_until = pause_reader

    from devops_cli.server.roadmap_reader import ValkeyReader
    from devops_cli.server.routes.roadmap_api import create_roadmap_api_router

    active_reader = roadmap_reader if roadmap_reader is not None else ValkeyReader(active_settings)
    app.state.roadmap_reader = active_reader

    app.middleware("http")(_service_headers_middleware)
    app.include_router(create_webhook_router(manager, consumers))
    app.include_router(
        create_roadmap_api_router(
            get_reader=lambda: app.state.roadmap_reader,
            get_tokens=lambda: active_settings.service.api.tokens,
            clock=service_clock,
            grafana_url=active_settings.grafana.url,
        )
    )

    @app.get("/readyz", include_in_schema=False)
    async def readyz() -> Response:
        if not manager.is_ready():
            return JSONResponse(status_code=503, content={"status": "not_ready"})
        return JSONResponse(status_code=200, content={"status": "ready"})

    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> Response:
        if not manager.is_healthy():
            return JSONResponse(status_code=503, content={"status": "unhealthy"})
        return JSONResponse(status_code=200, content={"status": "healthy"})

    @app.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(
            content=generate_latest(GLOBAL_METRICS.registry),
            media_type=CONTENT_TYPE_LATEST,
        )

    return app


def validate_service_mode(
    settings: Settings,
    *,
    reload: bool = False,
    workers: int = 1,
    raw_webhook_secret: str | None = None,
    has_private_key: bool | None = None,
) -> str:
    """Validate options, target repositories, GitHub App credentials, and App webhook secret.
    Preview mode runs no round, so it needs no repository and no credential (#10354).

    Returns the configured App webhook secret string.
    Raises ValueError when the configuration or options are invalid.
    """
    if reload:
        raise ValidationError("Service mode does not support auto-reload (--reload).")
    if workers > 1:
        raise ValidationError(
            "Service mode does not support multiple worker processes (--workers > 1)."
        )
    if settings.service.preview:
        return ""
    if not settings.service.repos:
        raise ValidationError(
            "Configuration error: service.repos must configure at least one target repository."
        )

    app_config = settings.service.github_app
    missing = [
        option
        for option, value in (
            ("service.github_app.app_id", app_config.app_id),
            ("service.github_app.installation_ids", app_config.installation_ids),
            ("service.github_app.slug", app_config.slug),
        )
        if not value
    ]
    if missing == ["service.github_app.installation_ids"]:
        raise ValidationError(MESSAGES.serve.github_app_installation_ids_empty)
    if missing:
        raise ValidationError(MESSAGES.serve.github_app_unset.format(settings=", ".join(missing)))

    missing_owners = sorted(
        {
            owner
            for repo in settings.service.repos
            if (owner := repo.partition("/")[0].strip().casefold())
            and app_config.installation_id_for(owner) is None
        }
    )
    if missing_owners:
        raise ValidationError(
            "Configuration error: service.github_app.installation_ids lacks installation IDs "
            f"for repository owner(s): {', '.join(missing_owners)}."
        )

    from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
    from devops_cli.core.process import acts_as_github_app

    key_present = acts_as_github_app() if has_private_key is None else has_private_key
    if not key_present:
        raise ValidationError(
            MESSAGES.serve.github_app_key_missing.format(
                login=app_config.bot_login, key_env=CONST_GITHUB_APP_PRIVATE_KEY_ENV
            )
        )

    secret = (
        get_service_github_app_webhook_secret(settings)
        if raw_webhook_secret is None
        else raw_webhook_secret
    )
    if not secret:
        raise ValidationError(
            "Configuration error: managed credential 'service.github_app.webhook_secret' is missing or empty."
        )
    return secret
