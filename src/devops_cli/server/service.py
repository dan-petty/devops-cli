"""Continuous background service mode engine for devops-cli."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import (
    AsyncIterator,
    Callable,
    Coroutine,
    Sequence,
)
from contextlib import asynccontextmanager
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
    CONST_ROADMAP_API_OPENAPI_PATH,
    CONST_SERVICE_BUDGET_READ_SECONDS,
    CONST_SERVICE_JOB_PROBE_SECONDS,
    CONST_SERVICE_METRIC_STATE_UNKEPT,
    CONST_SERVICE_PROBE_PATHS,
    CONST_SERVICE_RESEARCH_EXPIRY_SECONDS,
    CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
    CONST_SERVICE_SHARED_STATE_WAIT_SLICE_SECONDS,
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
    RoadmapRunError,
    SharedStateUnavailableError,
)
from devops_cli.exceptions.validation import ValidationError
from devops_cli.github.rate_limiter import set_request_gate
from devops_cli.github.repo_ref import RepoRef, repo_ref_or_none
from devops_cli.lang import MESSAGES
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
from devops_cli.telemetry.tracer import get_tracer
from devops_cli.valkey.cache import roadmap_state_tier

if TYPE_CHECKING:
    from wsgiref.simple_server import WSGIServer


logger = logging.getLogger(__name__)


class TriggerBatch(BaseModel):
    """Immutable batch of coalesced repository trigger events, with the subjects that the
    triggers name: the numbers of the issues that their events are about (#5553)."""

    model_config = ConfigDict(frozen=True)

    repo: str
    counts: dict[tuple[str, str, str], int]
    subjects: frozenset[int] = frozenset()


PauseReader = Callable[[Exception], datetime | None]
"""Reads the time a failed round's error names, before which no round starts, or None."""

IdentityReader = Callable[[Exception], bool]
"""Reads whether a failed round's error says GitHub refused the Service's identity."""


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

    Reads `round_hold` and `clock_skew` from `valkey-roadmap` at the start of each round, and writes
    GraphQL holds (`hold_graphql`) and identity halts (`halt`) through `SharedState`. Fails closed
    (`SharedStateUnavailableError`, exit 75) when `valkey-roadmap` does not answer within
    `wait_seconds` or lacks its sentinel.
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
            self._halted = halted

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
        if first:
            logger.error(
                MESSAGES.serve.identity_refused.format(
                    identity=self._identity, repo=repo, kind=type(exc).__name__, error=exc
                ),
                extra={"repo": repo, "identity": self._identity},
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
        except SharedStateUnavailableError:
            return False
        self._record_halt_state(hold == "halt")
        return hold is not None


def _repo_span_attributes(repo: str) -> dict[str, str]:
    """The OpenTelemetry VCS attributes of a span of `repo`, and none when `repo` is no
    `owner/name` (#4576)."""
    ref = repo_ref_or_none(repo)
    return {} if ref is None else ref.span_attributes


class ServiceManager:
    """Holds the state that the webhook routes share, runs the periodic tasks, and reports the
    lifecycle. With a `job_probe`, the manager runs it at the start and every hour, and it sets the
    gauge of the refused Job creates (#9493). With a `research_expiry`, the manager runs it at the
    start and every day, and it deletes the expired pages of the research index (#11227)."""

    def __init__(
        self,
        config: ServiceConfig,
        webhook_secret: str | None = None,
        clock: Callable[[], datetime] | None = None,
        sleep_func: Callable[[float], Coroutine[Any, Any, None]] = asyncio.sleep,
        pause_until: PauseReader = no_round_pause,
        identity_refused: IdentityReader = no_identity_refusal,
        *,
        shared_state: SharedState | None = None,
        windows: RequestWindows | None = None,
        delivery_marks: DeliveryMarks | None = None,
        shared_state_wait_seconds: float = CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
        shared_state_sleep: Callable[[float], None] | None = None,
        job_probe: Callable[[], object] | None = None,
        research_expiry: Callable[[], object] | None = None,
    ) -> None:
        self.config = config
        self.webhook_secret = webhook_secret or ""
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
        prime_service_counters(sorted(ref.key for ref in self.configured_repos))
        prime_state_gauges()
        # The catalogue loads every decision point, so it loads here, not at module import.
        from devops_cli.roadmap.decision_point import prime_decision_point_counters
        from devops_cli.roadmap.decision_registry import REGISTRY

        prime_decision_point_counters(REGISTRY)
        self._stop_event = threading.Event()
        self._ready = False
        self._draining = False
        self._job_probe = job_probe
        self._research_expiry = research_expiry
        self.periodic_tasks: list[asyncio.Task[None]] = []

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

    async def start(self) -> None:
        """Report ready, and start the periodic tasks. A pod in preview mode starts none."""
        self._ready = True
        if not self.config.preview:
            self._start_periodic_tasks()

    def _start_periodic_tasks(self) -> None:
        """Bound the GitHub requests of the process by the shared windows, and start each task."""
        if self.windows is not None:
            set_request_gate(self.windows.admit)
        for name, step, seconds, failed in (
            (
                "service-job-probe",
                self._job_probe,
                CONST_SERVICE_JOB_PROBE_SECONDS,
                MESSAGES.serve.job_probe_failed,
            ),
            (
                "service-research-expiry",
                self._research_expiry,
                CONST_SERVICE_RESEARCH_EXPIRY_SECONDS,
                MESSAGES.serve.research_expiry_failed,
            ),
            (
                "service-budget-read",
                None if self.windows is None else self.windows.report_spent,
                CONST_SERVICE_BUDGET_READ_SECONDS,
                MESSAGES.serve.budget_read_failed,
            ),
        ):
            if step is not None:
                self.periodic_tasks.append(
                    asyncio.create_task(self._repeat(step, seconds, failed), name=name)
                )

    async def _repeat(self, step: Callable[[], object], seconds: float, failed: str) -> None:
        """Run `step` at the start of the pod, and then every `seconds` until the stop (#9493,
        #11227). It runs in a thread, so a slow server delays no request. It reads no round hold,
        so a round that fails closed does not stop it. A step that raises any error logs `failed`
        with the trace and runs again after `seconds`: the task does not end for an error of one
        run, and no other task sees it."""
        while not self._stop_event.is_set():
            try:
                await asyncio.to_thread(step)
            except Exception as error:
                logger.error(
                    failed.format(kind=type(error).__name__, error=error, seconds=f"{seconds:g}"),
                    exc_info=True,
                )
            await self.sleep_func(seconds)

    def is_ready(self) -> bool:
        """Return True when service startup is complete and service is not draining."""
        return self._ready and not self._draining and not self._stop_event.is_set()

    def is_draining(self) -> bool:
        """Return True during shutdown drain."""
        return self._draining

    def is_healthy(self) -> bool:
        """Return True until the stop."""
        return not self._stop_event.is_set()

    async def drain_and_stop(self) -> bool:
        """Stop the stateless webhook router immediately (#4575).

        `uvicorn.Server.shutdown` waits for open HTTP requests before the lifespan shutdown calls
        this method. The router runs no row, so this closes the shared window state, cancels
        background tasks, and returns without waiting."""
        self._draining = True
        self._stop_event.set()
        begin_service_stop()
        if self.windows is not None:
            self.windows.close()
        for task in self.periodic_tasks:
            task.cancel()
        await asyncio.gather(*self.periodic_tasks, return_exceptions=True)

        set_request_gate(None)
        return True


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
    settings: Settings | None = None,
    webhook_secret: str | None = None,
    clock: Callable[[], datetime] | None = None,
    sleep_func: Callable[[float], Coroutine[Any, Any, None]] | None = None,
    pause_until: PauseReader | None = None,
    identity_refused: IdentityReader | None = None,
    consumers: Sequence[WebhookConsumer] | None = None,
    tracer_provider: TracerProvider | None = None,
    metrics_host: str = DEFAULT_REST_HOST,
    metrics_port: int | None = None,
    start_metrics: Callable[[str, int, CollectorRegistry], object] = start_metrics_server,
    check_grant: Callable[[], object] | None = None,
    shared_state: SharedState | None = None,
    windows: RequestWindows | None = None,
    delivery_marks: DeliveryMarks | None = None,
    shared_state_wait_seconds: float = CONST_SERVICE_SHARED_STATE_WAIT_SECONDS,
    shared_state_sleep: Callable[[float], None] | None = None,
    job_probe: Callable[[], object] | None = None,
    research_expiry: Callable[[], object] | None = None,
    roadmap_reader: Any = None,
) -> FastAPI:
    """Construct production FastAPI service application. `pause_until` and `identity_refused` read
    the error of a failed round for `RoundPause`; `consumers` take the webhook events, the roadmap
    consumer when none are given. `job_probe` and `research_expiry` go to `ServiceManager` (#9493,
    #11227).
    With a `metrics_port`, the start calls `start_metrics` to serve `GLOBAL_METRICS` on
    `metrics_host` and that port until the process exits, and the stop waits
    `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after the drain, so a scrape reads the counts of the
    drain after uvicorn closed its socket (#4876)."""
    active_settings = settings or load_settings()
    resolved_secret = _resolve_webhook_secret(active_settings, webhook_secret)
    service_clock = clock or (lambda: datetime.now(UTC))
    service_sleep = sleep_func or asyncio.sleep
    pause_reader = pause_until or no_round_pause

    _prepare_service_startup(resolved_secret, check_grant, preview=active_settings.service.preview)

    manager = ServiceManager(
        config=active_settings.service,
        webhook_secret=resolved_secret,
        clock=service_clock,
        sleep_func=service_sleep,
        pause_until=pause_reader,
        identity_refused=identity_refused or no_identity_refusal,
        shared_state=shared_state,
        windows=windows,
        delivery_marks=delivery_marks,
        shared_state_wait_seconds=shared_state_wait_seconds,
        shared_state_sleep=shared_state_sleep,
        job_probe=job_probe,
        research_expiry=research_expiry,
    )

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
