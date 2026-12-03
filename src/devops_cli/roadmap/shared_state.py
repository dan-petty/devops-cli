"""The keys that each pod of one GitHub App installation shares in `valkey-roadmap` (#4563).

Each pod that acts as the installation reads and writes these keys, so a cap or a hold that one
pod sets holds each pod (SERVICE_PATTERNS ST2). Each key name comes from `service_key`:

- `roadmap:v1:limits:*`: the moving windows of the GitHub requests of the installation. The open
  library `limits` keeps them with its Valkey storage on the pool of the client. One window counts
  each request in an hour. Two more windows count each request that makes content, in a minute
  and in an hour, under the secondary limits of GitHub (80 a minute and 500 an hour). A request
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

from cachetools import TTLCache
from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import RedisStorage
from limits.strategies import MovingWindowRateLimiter

from devops_cli.config.constants import (
    CONST_ROADMAP_DELIVERY_MARK_SECONDS,
    CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS,
    CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS,
    CONST_SERVICE_DELIVERY_LRU_CAPACITY,
)
from devops_cli.exceptions import ServiceStoppingError, SharedStateUnavailableError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import service_key
from devops_cli.lang import MESSAGES
from devops_cli.valkey.cache import ValkeyCacheTier, roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

SENTINEL_KEY = service_key("sentinel")
"""The key that shows that `valkey-roadmap` kept its data."""

WINDOW_KEY_PREFIX = service_key("limits")
"""The prefix of each key of the request windows. `limits` adds `:LIMITER/<scope>/...`."""

# The scope of each window: `all` counts each request, `content` each request that makes content.
_ALL = "all"
_CONTENT = "content"


@dataclass(frozen=True)
class RequestLimits:
    """The size of each shared request window of an installation."""

    per_hour: int
    """The requests of the installation in any one hour (`service.github_requests_per_hour`)."""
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
        return "graphql" if int(hold_end) > 0 else None

    def clock_skew(self) -> float:
        """The seconds by which the clock of the caller is ahead of the clock of the store (`TIME`),
        read at the middle of the call."""
        before = self._clock()
        with _fails_closed("the clock of the store"):
            seconds, micros = self._client.execute("TIME")
        after = self._clock()
        return (before + after) / 2 - (int(seconds) + int(micros) / 1_000_000)


class RequestWindows:
    """The moving windows of the GitHub requests of one installation, shared by each pod.

    `admit` takes the place of one request in each window that counts it, and waits while a
    window is full. Once `close` is called, a request that would wait raises
    `ServiceStoppingError`, so a stop does not wait for a window. Once `cut` is called, each
    request raises it, also one that the windows have room for. `sleep` waits the given seconds;
    by default the wait ends at a `close`.
    """

    def __init__(
        self,
        client: ValkeyClient,
        installation: str,
        limits: RequestLimits,
        *,
        sleep: Callable[[float], None] | None = None,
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
        self._all: tuple[RateLimitItem, ...] = (RateLimitItemPerHour(limits.per_hour),)
        self._content: tuple[RateLimitItem, ...] = (
            RateLimitItemPerMinute(limits.content_per_minute),
            RateLimitItemPerHour(limits.content_per_hour),
        )
        self._closed = threading.Event()
        self._cut = threading.Event()
        self._sleep = sleep

    def _windows(self, content: bool) -> Sequence[tuple[RateLimitItem, str]]:
        windows = [(item, _ALL) for item in self._all]
        if content:
            windows.extend((item, _CONTENT) for item in self._content)
        return windows

    def _take(self, content: bool) -> float | None:
        """Take a place in each window of the request, or give the seconds until each window
        has room. When another pod takes the last place between the read and the take, the
        places that this call took stay spent, and it gives 0: a window never holds more than
        its limit."""
        windows = self._windows(content)
        with _fails_closed("the request windows"):
            stats = [
                self._client.call(self._limiter.get_window_stats, item, self.installation, scope)
                for item, scope in windows
            ]
            resets = [stat.reset_time for stat in stats if stat.remaining < 1]
            if resets:
                return max(max(resets) - time.time(), 0.0)
            for item, scope in windows:
                if not self._client.call(self._limiter.hit, item, self.installation, scope):
                    return 0.0
        return None

    def admit(self, *, content: bool = False) -> None:
        """Take the place of one request, or wait until the windows have room. `content` counts
        the request in the windows of the requests that make content too."""
        while True:
            if self._cut.is_set():
                raise ServiceStoppingError(MESSAGES.serve.budget_cut)
            wait = self._take(content)
            if wait is None:
                return
            if self._closed.is_set():
                raise ServiceStoppingError(
                    MESSAGES.serve.shared_windows_closed.format(installation=self.installation)
                )
            seconds = min(
                max(wait, CONST_ROADMAP_WINDOW_WAIT_FLOOR_SECONDS),
                CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS,
            )
            if self._sleep is None:
                self._closed.wait(seconds)
            else:
                self._sleep(seconds)

    def spent(self, *, content: bool = False) -> int:
        """The requests in the hourly window of all requests, or with `content`, in the hourly
        window of the requests that make content."""
        item, scope = (self._content[-1], _CONTENT) if content else (self._all[0], _ALL)
        with _fails_closed("the request windows"):
            stats = self._client.call(
                self._limiter.get_window_stats, item, self.installation, scope
            )
        return item.amount - stats.remaining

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
        return service_key("delivery", f"{delivery_id}:{consumer}" if consumer else delivery_id)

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


__all__ = [
    "SENTINEL_KEY",
    "WINDOW_KEY_PREFIX",
    "DeliveryMarks",
    "RequestLimits",
    "RequestWindows",
    "SharedState",
    "shared_state_client",
]
