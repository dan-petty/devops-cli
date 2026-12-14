"""Shared Valkey job record lock for cross-process GitHub record writes (#4564).

When `roadmap.state.url` is configured, each record writer serializes on
`roadmap:v1:lock:record:<owner>/<name>:<n>` (built with `RepoRef.valkey_key`) using a
valkey-py `Lock` with `timeout=60` and `thread_local=False`, renewed every 20 seconds by a
daemon thread. As a coordination key (ADR 0047), an unreachable store fails closed with
`SharedStateUnavailableError` (exit 75). Without `roadmap.state.url`, writers keep the
process-local `_JOB_RECORD_LOCK`.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Protocol

from devops_cli.exceptions.roadmap import RoadmapRunError
from devops_cli.exceptions.valkey import ValkeyCommandError, ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.shared_state import _fails_closed
from devops_cli.valkey.cache import roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient, ValkeyLock

logger = logging.getLogger(__name__)

RECORD_LOCK_KIND = "lock:record"
RECORD_LOCK_TIMEOUT_SECONDS = 60
RECORD_LOCK_RENEW_INTERVAL_SECONDS = 20.0
_RENEW_JOIN_TIMEOUT_SECONDS = 2.0


class _ExtendableLock(Protocol):
    """Minimal lock surface required by `run_renewal_loop`."""

    def extend(self, additional_time: float, *, replace_ttl: bool = False) -> bool: ...


WaitFn = Callable[[threading.Event, float], bool]


def record_lock_key(repo: str | RepoRef, number: int) -> str:
    """Return `roadmap:v1:lock:record:<owner>/<name>:<n>` built via `RepoRef.valkey_key`."""
    ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
    return ref.valkey_key(RECORD_LOCK_KIND, str(number))


def _default_wait(stop_event: threading.Event, interval: float) -> bool:
    return stop_event.wait(interval)


def run_renewal_loop(
    lock: _ExtendableLock,
    stop_event: threading.Event,
    *,
    interval: float = RECORD_LOCK_RENEW_INTERVAL_SECONDS,
    timeout: int = RECORD_LOCK_TIMEOUT_SECONDS,
    wait: WaitFn | None = None,
) -> None:
    """Call `lock.extend(timeout, replace_ttl=True)` every `interval` seconds until `stop_event`."""
    waiter = _default_wait if wait is None else wait
    while not waiter(stop_event, interval):
        try:
            extended = lock.extend(timeout, replace_ttl=True)
        except ValkeyError:
            logger.warning("Stopped renewing record lock after Valkey error", exc_info=True)
            return
        if not extended:
            logger.warning("Stopped renewing record lock because ownership was lost")
            return


class RecordLockGuard:
    """Ownership guard for an active job record write lock."""

    def __init__(self, lock: ValkeyLock | None, *, repo: str, number: int, key: str | None) -> None:
        self._lock = lock
        self._repo = repo
        self._number = number
        self._key = key

    def check_owned(self) -> None:
        """Verify lock ownership before PATCH.

        Raises:
            SharedStateUnavailableError: When Valkey does not answer (exit 75).
            RoadmapRunError: When the lock key is no longer owned by this writer.
        """
        if self._lock is None:
            return
        with _fails_closed(f"the record lock {self._key}"):
            still_owned = self._lock.owned()
        if not still_owned:
            raise RoadmapRunError(
                f"Lost the job record lock for {self._repo}#{self._number} before PATCH.",
                details={"repo": self._repo, "number": self._number, "key": self._key},
            )


def _release_quietly(lock: ValkeyLock, key: str) -> None:
    """Release `lock`, ignoring ownership errors if the key already expired or was deleted."""
    try:
        lock.release()
    except ValkeyCommandError:
        logger.debug("Record lock %s was already released or lost during cleanup", key)
    except ValkeyError:
        logger.warning("Failed to release record lock %s during cleanup", key, exc_info=True)


def _resolve_state_client(client: ValkeyClient | None) -> ValkeyClient | None:
    if client is not None:
        return client
    tier = roadmap_state_tier()
    return None if tier is None else tier.client


@contextmanager
def acquire_record_lock(
    repo: str,
    number: int,
    *,
    client: ValkeyClient | None = None,
    process_lock: threading.Lock,
    timeout: int = RECORD_LOCK_TIMEOUT_SECONDS,
    renew_interval: float = RECORD_LOCK_RENEW_INTERVAL_SECONDS,
) -> Iterator[RecordLockGuard]:
    """Acquire the Valkey record lock when `roadmap.state.url` is active, else `process_lock`."""
    active_client = _resolve_state_client(client)
    if active_client is None:
        with process_lock:
            yield RecordLockGuard(None, repo=repo, number=number, key=None)
        return

    key = record_lock_key(repo, number)
    lock = active_client.lock(key, timeout=timeout, thread_local=False)
    with _fails_closed(f"the record lock {key}"):
        acquired = lock.acquire(blocking=True)
    if not acquired:
        raise RoadmapRunError(
            f"Could not acquire the job record lock for {repo}#{number}.",
            details={"repo": repo, "number": number, "key": key},
        )

    stop_event = threading.Event()
    renewer = threading.Thread(
        target=run_renewal_loop,
        args=(lock, stop_event),
        kwargs={"interval": renew_interval, "timeout": timeout},
        name=f"record-lock-renew-{number}",
        daemon=True,
    )
    renewer.start()
    try:
        yield RecordLockGuard(lock, repo=repo, number=number, key=key)
    finally:
        stop_event.set()
        renewer.join(timeout=_RENEW_JOIN_TIMEOUT_SECONDS)
        _release_quietly(lock, key)
