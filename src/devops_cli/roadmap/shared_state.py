"""The keys that each pod of one GitHub App installation shares in `valkey-roadmap` (#4563).

Each pod that acts as the installation reads and writes these keys, so a cap or a hold that one
pod sets holds each pod (SERVICE_PATTERNS ST2). Each key name comes from `service_key`:

- `roadmap:v1:limits:*`: the moving windows of the GitHub requests of the installation. The open
  library `limits` keeps them with its Valkey storage on the pool of the client. One window for
  each rate-limit resource of GitHub (`core`, `graphql`, `search`) counts its requests in an hour.
  Two more windows count each request that makes content, in a minute and in an hour, under the
  secondary limits of GitHub (80 a minute and 500 an hour). A request
  takes a place in each window that counts it, or it waits. A 304 keeps its place: `limits` has
  no refund.
- `roadmap:v1:hold:graphql:<installation>`: the reset of a refusal of the GraphQL budget. The key
  expires at the reset (`SET ... EXAT`), and a later reset moves the expiry (`EXPIREAT ... GT`).
- `roadmap:v1:halt:<installation>`: a refusal of the identity. It has no TTL. Only
  `devops roadmap halt --clear --confirm` deletes it.
- `roadmap:v1:sentinel`: written one time, on a new store. A store with no sentinel lost its
  data, and each coordination read then fails closed.
- `roadmap:v1:delivery:<id>[:<consumer>]`: a webhook delivery that its consumer accepted, for
  `CONST_ROADMAP_DELIVERY_MARK_SECONDS`.

The windows, the hold, the halt and the sentinel are coordination keys. A local copy would let
each pod pass the cap, so a failed read or write of one raises `SharedStateUnavailableError`
(exit status 75). The delivery marks are cache keys: GitHub can send a delivery again, so while
the store does not answer, a mark falls back to a local cache of the process.

`limits` stamps each entry of a window with the clock of the caller (`acquire_moving_window.lua`
of limits 5.8.0 gets the time as an argument), not with the clock of Valkey. `clock_skew` measures
the clock of the caller against `TIME`, so a pod can show how far its windows drift.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote

from cachetools import TTLCache
from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import RedisStorage
from limits.strategies import MovingWindowRateLimiter

from devops_cli.config.constants import (
    CONST_GITHUB_RATE_LIMIT_RESOURCES,
    CONST_ROADMAP_DELIVERY_MARK_SECONDS,
    CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS,
    CONST_ROADMAP_WINDOW_WAIT_LOG_SECONDS,
    CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS,
    CONST_SERVICE_DELIVERY_LRU_CAPACITY,
    CONST_SERVICE_METRIC_BUDGET_HOLDS,
    CONST_SERVICE_METRIC_BUDGET_LIMIT,
    CONST_SERVICE_METRIC_BUDGET_SPENT,
)
from devops_cli.core import clock
from devops_cli.exceptions import (
    RequestWindowFullError,
    ServiceStoppingError,
    SharedStateUnavailableError,
)
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import service_key
from devops_cli.lang import MESSAGES
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from devops_cli.valkey.cache import ValkeyCacheTier, roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

SENTINEL_KEY = service_key("sentinel")
"""The key that shows that `valkey-roadmap` kept its data."""

WINDOW_KEY_PREFIX = service_key("limits")
"""The prefix of each key of the request windows. `limits` adds `:LIMITER/<scope>/...`."""

# The scope of the windows that count each request that makes content. The scope of each other
# window is the rate-limit resource of its requests, and the budget is the one of `core` (#11446).
_CORE = "core"
_CONTENT = "content"


@dataclass(frozen=True)
class RequestLimits:
    """The size of each shared request window of an installation."""

    per_hour: int
    """The requests of the installation in any one hour, for each rate-limit resource of GitHub
    (`service.github_requests_per_hour`)."""
    content_per_minute: int
    """The requests that make content in any one minute, under GitHub's 80."""
    content_per_hour: int
    """The requests that make content in any one hour, under GitHub's 500."""


@contextmanager
def _fails_closed(what: str) -> Iterator[None]:
    """Raise `SharedStateUnavailableError` for a failed command of `what`."""
    try:
        yield
    except ValkeyError as exc:
        raise SharedStateUnavailableError(
            MESSAGES.serve.shared_state_unavailable.format(
                what=what, kind=type(exc).__name__, error=exc
            ),
            details={"what": what},
        ) from exc


def shared_state_client() -> ValkeyClient:
    """The client of `valkey-roadmap` of the process. Raises `SharedStateUnavailableError` when
    `roadmap.state.url` names no store, because no coordination key is then shared."""
    tier = roadmap_state_tier()
    if tier is None:
        raise SharedStateUnavailableError(MESSAGES.serve.shared_state_unconfigured)
    return tier.client


class SharedState:
    """The hold, the halt and the sentinel of one installation in `valkey-roadmap`.

    `clock` gives the time of the caller in seconds since the epoch. Each method fails closed.
    """

    def __init__(
        self,
        client: ValkeyClient,
        installation: str,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._client = client
        self.installation = installation
        self._clock = clock
        self.hold_key = service_key("hold", f"graphql:{installation}")
        self.halt_key = self.halt_key_of(installation)

    @staticmethod
    def halt_key_of(installation: str) -> str:
        """The key of the halt of `installation`."""
        return service_key("halt", installation)

    def require_sentinel(self) -> None:
        """Raise `SharedStateUnavailableError` when the store holds no sentinel."""
        with _fails_closed("the sentinel"):
            present = self._client.execute("EXISTS", SENTINEL_KEY)
        if not present:
            raise SharedStateUnavailableError(
                MESSAGES.serve.shared_state_sentinel_missing.format(key=SENTINEL_KEY),
                details={"key": SENTINEL_KEY},
            )

    def write_sentinel(self) -> bool:
        """Write the sentinel when the store holds none, and give whether this call wrote it."""
        stamp = datetime.fromtimestamp(self._clock(), UTC).isoformat(timespec="seconds")
        with _fails_closed("the sentinel"):
            return self._client.execute("SET", SENTINEL_KEY, stamp, "NX") is not None

    def hold_graphql(self, reset: datetime) -> bool:
        """Hold each round of the installation until `reset`. Give whether the hold now ends
        later than before: a reset that is not after the clock, or not after the hold that the
        store keeps, changes nothing."""
        at = math.ceil(reset.timestamp())
        if at <= self._clock():
            return False
        with _fails_closed("the GraphQL hold"):
            if self._client.execute("SET", self.hold_key, str(at), "EXAT", at, "NX") is not None:
                return True
            return bool(self._client.execute("EXPIREAT", self.hold_key, at, "GT"))

    def graphql_hold(self) -> datetime | None:
        """The time at which the GraphQL hold of the installation ends, or None with no hold."""
        with _fails_closed("the GraphQL hold"):
            at = int(self._client.execute("EXPIRETIME", self.hold_key))
        return datetime.fromtimestamp(at, UTC) if at > 0 else None

    def halt(self, record: str) -> bool:
        """Halt each round of the installation for good, with `record` as the reason. Give whether
        this call set the halt: a halt that the store keeps already stays as it is."""
        with _fails_closed("the halt"):
            return self._client.execute("SET", self.halt_key, record, "NX") is not None

    def halt_record(self) -> str | None:
        """The reason of the halt of the installation, or None when it is not halted."""
        with _fails_closed("the halt"):
            value = self._client.execute("GET", self.halt_key)
        return None if value is None else str(value)

    def clear_halt(self) -> bool:
        """Delete the halt of the installation, and give whether there was one."""
        with _fails_closed("the halt"):
            return bool(self._client.execute("DEL", self.halt_key))

    def round_hold(self) -> str | None:
        """Why no round of the installation may start now: `halt`, `graphql`, or None. Raises
        `SharedStateUnavailableError` when the store does not answer or holds no sentinel."""
        with _fails_closed("the round holds"):
            sentinel, halted, hold_end = self._client.pipeline(
                [("EXISTS", SENTINEL_KEY), ("EXISTS", self.halt_key), ("EXPIRETIME", self.hold_key)]
            )
        if not int(sentinel):
            raise SharedStateUnavailableError(
                MESSAGES.serve.shared_state_sentinel_missing.format(key=SENTINEL_KEY),
                details={"key": SENTINEL_KEY},
            )
        if int(halted):
            return "halt"
        return "graphql" if int(hold_end) > self._clock() else None

    def clock_skew(self) -> float:
        """The seconds by which the clock of the caller is ahead of the clock of the store (`TIME`),
        read at the middle of the call."""
        before = self._clock()
        with _fails_closed("the clock of the store"):
            seconds, micros = self._client.execute("TIME")
        after = self._clock()
        return (before + after) / 2 - (int(seconds) + int(micros) / 1_000_000)


def _name(item: RateLimitItem, scope: str) -> str:
    """The name of a window in the log, such as `content/minute`."""
    return f"{scope}/{item.GRANULARITY.name}"


def _report_spent(resource: str, spent: int) -> None:
    """Report the spent requests of the budget, which are the ones of `core`."""
    if resource == _CORE:
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_BUDGET_SPENT, float(spent))


class RequestWindows:
    """The moving windows of the GitHub requests of one installation, shared by each pod.

    Each rate-limit resource of GitHub (`core`, `graphql`, `search`) has an hourly window of its
    own, because GitHub has a limit for each: a GraphQL request takes no place of a REST request.
    A request that makes content also counts in the two content windows. `admit` takes the place of
    one request in each window that counts it, and waits while a window is full. Once `close` is
    called, a request that would wait raises `ServiceStoppingError`, so a stop does not wait for a
    window. Once `cut` is called, each request raises it, also one that the windows have room for.
    `sleep` waits the given seconds; by default the wait ends at a `close`. `wait_end` is the number
    of seconds after which a request that meets a full window raises `RequestWindowFullError`; by
    default a wait has no end.
    """

    def __init__(
        self,
        client: ValkeyClient,
        installation: str,
        limits: RequestLimits,
        *,
        sleep: Callable[[float], None] | None = None,
        wait_end: float | None = None,
    ) -> None:
        self._client = client
        self.installation = installation
        # limits 5.8.0 annotates the pool as the one of redis-py, and takes the one of valkey-py
        # for the scheme `valkey://` (`RedisStorage.__init__`).
        storage = RedisStorage(
            "valkey://",
            connection_pool=client.connection_pool,  # type: ignore[arg-type]
            key_prefix=WINDOW_KEY_PREFIX,
        )
        self._limiter = MovingWindowRateLimiter(storage)
        self._hourly: RateLimitItem = RateLimitItemPerHour(limits.per_hour)
        self._content: tuple[RateLimitItem, ...] = (
            RateLimitItemPerMinute(limits.content_per_minute),
            RateLimitItemPerHour(limits.content_per_hour),
        )
        self._closed = threading.Event()
        self._cut = threading.Event()
        self._sleep = sleep
        self._wait_end = None if wait_end is None else clock.monotonic() + wait_end
        self._wait_lock = threading.Lock()
        self._waiting = 0
        self._wait_started = 0.0
        self._waited = 0.0
        self._holding: set[str] = set()
        GLOBAL_METRICS.set_gauge(CONST_SERVICE_METRIC_BUDGET_LIMIT, float(limits.per_hour))

    @property
    def limit(self) -> int:
        """The hourly limit of the requests of one resource for this installation."""
        return self._hourly.amount

    def waited(self) -> float:
        """The seconds in which a request of this process waited for a full window. The waits of two
        requests at the same time count one time, so the value never grows faster than the clock."""
        with self._wait_lock:
            now = clock.monotonic() - self._wait_started if self._waiting else 0.0
            return self._waited + now

    @contextmanager
    def _wait_counted(self) -> Iterator[None]:
        """Count the time of the block in `waited`."""
        with self._wait_lock:
            if not self._waiting:
                self._wait_started = clock.monotonic()
            self._waiting += 1
        try:
            yield
        finally:
            with self._wait_lock:
                self._waiting -= 1
                if not self._waiting:
                    self._waited += clock.monotonic() - self._wait_started

    def _windows(self, content: bool, resource: str) -> Sequence[tuple[RateLimitItem, str]]:
        windows = [(self._hourly, resource)]
        if content:
            windows.extend((item, _CONTENT) for item in self._content)
        return windows

    def _take(self, content: bool, resource: str) -> tuple[str, float] | None:
        """Take a place in each window of the request, or give the full window that has room last,
        as `<scope>/<granularity>`, and the seconds until then. When another pod takes the last
        place between the read and the take, the places that this call took stay spent, and it
        gives 0 seconds: a window never holds more than its limit."""
        windows = self._windows(content, resource)
        with _fails_closed("the request windows"):
            stats = [
                self._client.call(self._limiter.get_window_stats, item, self.installation, scope)
                for item, scope in windows
            ]
            resets = [
                (stat.reset_time, _name(item, scope))
                for (item, scope), stat in zip(windows, stats, strict=True)
                if stat.remaining < 1
            ]
            spent = self._hourly.amount - stats[0].remaining
            if resets:
                _report_spent(resource, spent)
                full = {name for _, name in resets}
                if not full & self._holding:
                    GLOBAL_METRICS.increment_counter(CONST_SERVICE_METRIC_BUDGET_HOLDS)
                self._holding |= full
                reset_time, window = max(resets)
                return window, max(reset_time - time.time(), 0.0)
            for item, scope in windows:
                if not self._client.call(self._limiter.hit, item, self.installation, scope):
                    return _name(item, scope), 0.0
            self._holding -= {_name(item, scope) for item, scope in windows}
            _report_spent(resource, min(spent + 1, self._hourly.amount))
        return None

    def admit(self, *, content: bool = False, resource: str = _CORE) -> None:
        """Take the place of one request of `resource`, or wait until the windows have room.
        `content` counts the request in the windows of the requests that make content too. A wait of
        `CONST_ROADMAP_WINDOW_WAIT_LOG_SECONDS` writes one log line that names the full window."""
        from devops_cli.github.request_scope import request_labels
        from devops_cli.telemetry.instruments import SERVICE_BUDGET_WAIT_SECONDS, emit

        start = time.perf_counter()
        waited = 0.0
        logged = False
        try:
            while True:
                if self._cut.is_set():
                    raise ServiceStoppingError(MESSAGES.serve.budget_cut)
                full = self._take(content, resource)
                if full is None:
                    return
                window, wait = full
                if self._closed.is_set():
                    raise ServiceStoppingError(
                        MESSAGES.serve.shared_windows_closed.format(installation=self.installation)
                    )
                if self._wait_end is not None and clock.monotonic() >= self._wait_end:
                    raise RequestWindowFullError(
                        MESSAGES.serve.window_stays_full.format(
                            window=window, installation=self.installation, waited=self.waited()
                        )
                    )
                seconds = min(
                    max(wait, CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS),
                    CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS,
                )
                with self._wait_counted():
                    if self._sleep is None:
                        self._closed.wait(seconds)
                    else:
                        self._sleep(seconds)
                waited += seconds
                if not logged and waited >= CONST_ROADMAP_WINDOW_WAIT_LOG_SECONDS:
                    logged = True
                    logger.warning(
                        MESSAGES.serve.window_wait.format(
                            window=window,
                            installation=self.installation,
                            row=request_labels()["row"],
                            waited=waited,
                            seconds=max(0.0, wait - seconds),
                        )
                    )
        finally:
            emit(
                SERVICE_BUDGET_WAIT_SECONDS,
                max(0.0, time.perf_counter() - start),
                {"row": request_labels()["row"]},
            )

    def spent(self, *, content: bool = False) -> int:
        """The requests in the hourly window of `core`, or with `content`, in the hourly window of
        the requests that make content."""
        item, scope = (self._content[-1], _CONTENT) if content else (self._hourly, _CORE)
        with _fails_closed("the request windows"):
            stats = self._client.call(
                self._limiter.get_window_stats, item, self.installation, scope
            )
        return item.amount - stats.remaining

    def remaining_ratio(self) -> float:
        """The free part of the fuller one of two hourly windows, from 0 to 1: the requests of
        `core`, and the requests that make content. The sweep skips its low-priority rows by it
        (#11266)."""
        return min(
            max(0.0, 1 - self.spent(content=content) / item.amount)
            for item, content in ((self._hourly, False), (self._content[-1], True))
        )

    def clear(self) -> None:
        """Delete each window of the installation. `limits` sends one DEL of the exact key of
        each window, and no KEYS, which the ACL users of the store may not run (#9468)."""
        with _fails_closed("the request windows"):
            for item, scope in (
                *((self._hourly, resource) for resource in CONST_GITHUB_RATE_LIMIT_RESOURCES),
                *((item, _CONTENT) for item in self._content),
            ):
                self._client.call(self._limiter.clear, item, self.installation, scope)

    def close(self) -> None:
        """End the waits of the requests that the windows have no room for, and refuse the ones
        that come after."""
        self._closed.set()

    def cut(self) -> None:
        """Refuse each request from now on, also one the windows have room for."""
        self._cut.set()
        self._closed.set()


class DeliveryMarks:
    """The webhook deliveries that a consumer accepted, shared by each router process.

    A mark is a cache key: GitHub can send the delivery again. While `tier` does not answer, or
    with no tier, the marks of the process are in a local cache with the same TTL, which holds at
    most `CONST_SERVICE_DELIVERY_LRU_CAPACITY` marks. The tier counts each failed command.
    """

    def __init__(self, tier: ValkeyCacheTier | None) -> None:
        self._tier = tier
        self._local: TTLCache[str, bool] = TTLCache(
            maxsize=CONST_SERVICE_DELIVERY_LRU_CAPACITY, ttl=CONST_ROADMAP_DELIVERY_MARK_SECONDS
        )
        self._lock = threading.Lock()

    @staticmethod
    def key(delivery_id: str, consumer: str = "") -> str:
        """The key of the mark of `delivery_id` for `consumer`."""
        safe_id = quote(delivery_id, safe="._-:")
        return service_key("delivery", f"{safe_id}:{consumer}" if consumer else safe_id)

    def is_seen(self, delivery_id: str, consumer: str = "") -> bool:
        """Whether `consumer` accepted `delivery_id` in the TTL, in any router process."""
        key = self.key(delivery_id, consumer)
        with self._lock:
            if key in self._local:
                return True
        return self._tier is not None and self._tier.get(key) is not None

    def mark_seen(self, delivery_id: str, consumer: str = "") -> None:
        """Record that `consumer` accepted `delivery_id`."""
        key = self.key(delivery_id, consumer)
        with self._lock:
            self._local[key] = True
        if self._tier is not None:
            self._tier.set(key, "1", ex=CONST_ROADMAP_DELIVERY_MARK_SECONDS)


def installation_id_from_settings(repo: str | None = None) -> str:
    """Resolve the GitHub App installation ID for `repo` (or the configured installation) as a
    string. Returns `'default'` when no installation ID is configured."""
    from devops_cli.config.settings import load_settings

    app_cfg = load_settings().service.github_app
    if repo and "/" in repo:
        owner = repo.partition("/")[0].strip().casefold()
        found = app_cfg.installation_id_for(owner)
        if found is not None:
            return str(found)
    if app_cfg.installation_ids:
        return str(next(iter(app_cfg.installation_ids.values())))
    return "default"


def shared_state_of(repo: str) -> SharedState | None:
    """The shared state of the installation of `repo`, or None when `roadmap.state.url` names no
    store, as on a workstation."""
    tier = roadmap_state_tier()
    if tier is None:
        return None
    return SharedState(tier.client, installation_id_from_settings(repo))


def request_limits_from_settings() -> RequestLimits:
    """Build `RequestLimits` from `service.github_requests_per_hour` and content window settings."""
    from devops_cli.config.settings import load_settings

    svc = load_settings().service
    return RequestLimits(
        per_hour=svc.github_requests_per_hour,
        content_per_minute=svc.github_content_requests_per_minute,
        content_per_hour=svc.github_content_requests_per_hour,
    )


def install_shared_windows(
    repo: str | None = None,
    *,
    installation: str | None = None,
    limits: RequestLimits | None = None,
    client: ValkeyClient | None = None,
    optional: bool = False,
    wait_end: float | None = None,
) -> RequestWindows | None:
    """Install shared `RequestWindows` as the process GitHub request gate and disable the per-pod
    quota ledger file (#4563). Fails closed (`SharedStateUnavailableError`, exit 75) when
    `valkey-roadmap` is unreachable or holds no sentinel. When `optional` is True and
    `roadmap.state.url` is unset (local workstation run), returns None without installing a gate.
    `wait_end` is the one of `RequestWindows`."""
    from devops_cli.github.rate_limiter import disable_quota_ledger, set_request_gate

    if client is None:
        tier = roadmap_state_tier()
        if tier is None:
            if optional:
                return None
            raise SharedStateUnavailableError(MESSAGES.serve.shared_state_unconfigured)
        active_client = tier.client
    else:
        active_client = client
    active_installation = (
        installation if installation is not None else installation_id_from_settings(repo)
    )
    active_limits = limits if limits is not None else request_limits_from_settings()
    SharedState(active_client, active_installation).require_sentinel()
    windows = RequestWindows(active_client, active_installation, active_limits, wait_end=wait_end)
    disable_quota_ledger(disabled=True)
    set_request_gate(windows.admit)
    return windows


__all__ = [
    "SENTINEL_KEY",
    "WINDOW_KEY_PREFIX",
    "DeliveryMarks",
    "RequestLimits",
    "RequestWindows",
    "SharedState",
    "install_shared_windows",
    "installation_id_from_settings",
    "request_limits_from_settings",
    "shared_state_client",
    "shared_state_of",
]
