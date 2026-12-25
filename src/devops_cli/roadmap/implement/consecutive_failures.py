"""Consecutive failures tracking and state persistence (#3069).

A sweep pod sends `devops_cli_service_implement_consecutive_failures` over OTLP with the labels
`repo` and `class`. A failure increments the gauge of that class. A failure is a stop, or a Job
that failed with no result on an item that the round does not stop, such as an item that closed
during the run (#8176). A failure of another class or a delivered item resets the earlier gauge to
zero. The state is kept in a record file across restarts.

**Hold** (#11389). `CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS` stops of the class
`job_start_failed` in a row begin a hold of the implement lane of the repository. The record of the
count keeps it, and only a Job that recorded tokens or a delivery ends it. `hold_refuses` says
whether the lane may start one test Job. With no `valkey-roadmap`, the process keeps the hold and
the record file does not: after a restart, the next stop of the class begins it again.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS,
    CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS,
    CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME,
)
from devops_cli.output.file_writer import write_json_file
from devops_cli.roadmap.failure import FailureClass
from devops_cli.telemetry.instruments import SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES, emit

if TYPE_CHECKING:
    from devops_cli.roadmap.state_stores import ConsecutiveFailure
    from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

_DEFAULT_TRACKER: ConsecutiveFailures | None = None


def _parse_entry(item: object) -> tuple[str, str, int] | None:
    if not isinstance(item, (list, tuple)) or len(item) != 3:
        return None
    repo, failure_class, count = item
    if isinstance(repo, str) and isinstance(failure_class, str) and isinstance(count, (int, float)):
        return repo, failure_class, int(count)
    return None


@dataclass(frozen=True)
class ImplementHold:
    """The hold of the implement lane of one repository: the time when it began, the time of the
    last stop, and the digest of the runner image of that stop, empty when no digest is on record.
    The cause of each hold is the class `job_start_failed`."""

    since: datetime
    last_at: datetime
    job_digest: str = ""


def hold_refuses(hold: ImplementHold, *, digest: str | None, now: datetime) -> bool:
    """Whether `hold` still refuses the test Job at `now`, for the lane whose runner image has
    `digest`. One test Job may run when the image differs from the image of the last stop, or
    `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS` after that stop. A digest that is not
    known does not show a new image."""
    wait = timedelta(seconds=CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS)
    if now - hold.last_at >= wait:
        return False
    return not (digest and hold.job_digest and digest != hold.job_digest)


def _hold_since(
    current: ConsecutiveFailure | None, klass: FailureClass, count: int, tokens: int, at: datetime
) -> datetime | None:
    """When the hold after a stop began, or None for no hold. A stop with tokens ends a hold. A
    stop with no token keeps it, whatever its class."""
    if tokens > 0:
        return None
    if current is not None and current.hold_since is not None:
        return current.hold_since
    begins = (
        klass is FailureClass.JOB_START_FAILED
        and count >= CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS
    )
    return at if begins else None


class ConsecutiveFailures:
    """Tracks consecutive failures by class and repository across Service restarts.

    When `valkey-roadmap` is configured (`client` or `roadmap.state.url`), reads and writes the
    `consecutive` field of `roadmap:v1:failures:<owner>/<name>` and fails closed on Valkey errors
    without writing a local file (#4565).
    """

    def __init__(
        self,
        record: Path | None = None,
        *,
        client: ValkeyClient | None = None,
    ) -> None:
        self._record = record
        self._client = client
        self._lock = threading.Lock()
        self._failures: dict[str, ConsecutiveFailure] = {}
        if record is not None and record.exists() and self._active_client() is None:
            self._load(record)

    def _active_client(self) -> ValkeyClient | None:
        from devops_cli.roadmap.state_stores import active_state_client

        return active_state_client(self._client)

    def _load(self, record: Path) -> None:
        from devops_cli.roadmap.state_stores import ConsecutiveFailure

        try:
            entries = json.loads(record.read_text(encoding="utf-8"))
            if not isinstance(entries, list):
                return
            for item in entries:
                parsed = _parse_entry(item)
                if parsed is None:
                    continue
                repo, failure_class, count = parsed
                self._failures[repo] = ConsecutiveFailure(failure_class, count)
                emit(
                    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
                    float(count),
                    {"repo": repo, "class": failure_class},
                )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("Failed to load consecutive failures from %s: %s", record, exc)

    def _read_locked(self, client: ValkeyClient | None, repo: str) -> ConsecutiveFailure | None:
        from devops_cli.roadmap.state_stores import read_consecutive_failure

        if client is None:
            return self._failures.get(repo)
        return read_consecutive_failure(client, repo)

    def failed(
        self,
        repo: str,
        failure_class: str,
        *,
        tokens: int = 0,
        job_digest: str = "",
        at: datetime | None = None,
    ) -> int:
        """Record a failure of class `failure_class` for `repo`, of a Job that recorded `tokens`
        and ran the runner image `job_digest`, at `at` or now."""
        from devops_cli.roadmap.state_stores import ConsecutiveFailure, write_consecutive_failure

        # Validates that failure_class belongs to FailureClass taxonomy.
        klass = FailureClass(failure_class)
        client = self._active_client()
        with self._lock:
            current = self._read_locked(client, repo)
            count = 1
            if current is not None and current.failure_class == klass.value:
                count = current.count + 1
            elif current is not None:
                emit(
                    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
                    0.0,
                    {"repo": repo, "class": current.failure_class},
                )
            last_at = at or datetime.now(UTC)
            record = ConsecutiveFailure(
                klass.value,
                count,
                last_at=last_at,
                hold_since=_hold_since(current, klass, count, tokens, last_at),
                job_digest=job_digest,
            )
            if client is not None:
                write_consecutive_failure(client, repo, record)
            self._failures[repo] = record
            emit(
                SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
                float(count),
                {"repo": repo, "class": klass.value},
            )
            if client is None:
                self._keep_locked()
            return count

    def hold(self, repo: str) -> ImplementHold | None:
        """The hold of the implement lane of `repo`, or None when the lane is not held (#11389)."""
        client = self._active_client()
        with self._lock:
            current = self._read_locked(client, repo)
        if current is None or current.hold_since is None:
            return None
        return ImplementHold(
            since=current.hold_since,
            last_at=current.last_at or current.hold_since,
            job_digest=current.job_digest,
        )

    def delivered(self, repo: str) -> None:
        """Record a delivered item for `repo`, resetting any earlier consecutive failures gauge."""
        from devops_cli.roadmap.state_stores import (
            clear_consecutive_failure,
            read_consecutive_failure,
        )

        client = self._active_client()
        with self._lock:
            current = (
                read_consecutive_failure(client, repo)
                if client is not None
                else self._failures.pop(repo, None)
            )
            if client is not None:
                clear_consecutive_failure(client, repo)
                self._failures.pop(repo, None)
            if current is not None:
                emit(
                    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
                    0.0,
                    {"repo": repo, "class": current.failure_class},
                )
                if client is None:
                    self._keep_locked()

    def count(self, repo: str, failure_class: str) -> int:
        """Return the current consecutive failures count for `repo` and `failure_class`."""
        client = self._active_client()
        with self._lock:
            current = self._read_locked(client, repo)
            if current is not None and current.failure_class == failure_class:
                return current.count
            return 0

    def _keep_locked(self) -> None:
        if self._record is not None:
            try:
                payload = [
                    [repo, held.failure_class, held.count] for repo, held in self._failures.items()
                ]
                write_json_file(self._record, payload, indent=2, atomic=True)
            except OSError as exc:
                logger.error(
                    "Failed to write consecutive failures to %s: %s",
                    self._record,
                    exc,
                    exc_info=True,
                )


def get_consecutive_failures(record: Path | None = None) -> ConsecutiveFailures:
    """Return the global or configured consecutive failures tracker."""
    global _DEFAULT_TRACKER
    if record is not None:
        return ConsecutiveFailures(record=record)
    if _DEFAULT_TRACKER is None:
        from devops_cli.roadmap.run import service_state_dir

        state_dir = service_state_dir()
        record_path = state_dir / CONST_SERVICE_CONSECUTIVE_FAILURES_FILENAME
        _DEFAULT_TRACKER = ConsecutiveFailures(record=record_path)
    return _DEFAULT_TRACKER


def reset_consecutive_failures() -> None:
    """Reset the singleton instance for testing."""
    global _DEFAULT_TRACKER
    _DEFAULT_TRACKER = None


__all__ = [
    "ConsecutiveFailures",
    "ImplementHold",
    "get_consecutive_failures",
    "hold_refuses",
    "reset_consecutive_failures",
]
