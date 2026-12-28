"""Transaction, audit trail, SIGTERM, and telemetry helpers for project brain upkeep (#4687)."""

from __future__ import annotations

import json
import logging
import signal
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import chain
from typing import Any, Final

from devops_cli.config.constants import CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_index import SCHEMA
from devops_cli.roadmap.brain_proposals import PROPOSAL_OUTCOMES
from devops_cli.telemetry.instruments import (
    BRAIN_ENTRIES_CHANGED_TOTAL,
    BRAIN_KEYS_REMOVED_TOTAL,
    BRAIN_PROPOSALS_TOTAL,
    BRAIN_REVIEW_TOTAL,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_TASK_RUNS_TOTAL,
    emit,
    prime_counter,
)

logger = logging.getLogger("devops_cli.roadmap.brain")

_RUN_KIND: Final[str] = "brain-run"
_SCAN_COUNT: Final[int] = 500

TASK_RESULT_PAIRS: Final[tuple[tuple[str, str], ...]] = (
    ("repair", "ok"),
    ("repair", "stopped"),
    ("repair", "tempfail"),
    ("repair", "off"),
    ("repair", "planned"),
    ("proposals", "ok"),
    ("proposals", "tempfail"),
    ("proposals", "off"),
    ("proposals", "planned"),
    ("consolidate", "ok"),
    ("consolidate", "partial"),
    ("consolidate", "tempfail"),
    ("consolidate", "off"),
    ("consolidate", "planned"),
    ("evaluate", "ok"),
    ("evaluate", "partial"),
    ("evaluate", "tempfail"),
    ("evaluate", "off"),
    ("evaluate", "planned"),
    ("review", "ok"),
    ("review", "partial"),
    ("review", "tempfail"),
    ("review", "off"),
    ("review", "planned"),
    ("daily", "ok"),
    ("daily", "partial"),
    ("daily", "stopped"),
    ("daily", "tempfail"),
    ("daily", "off"),
    ("daily", "planned"),
)
"""The (task, result) pairs that `record_task_metrics` records, a closed set (#9153, #9640)."""

REVIEW_VERDICTS: Final[tuple[tuple[str, str], ...]] = (
    ("topic", "add"),
    ("topic", "refuse"),
    ("topic", "none"),
    ("approval", "approve"),
    ("approval", "publish"),
    ("approval", "refuse"),
    ("approval", "none"),
    ("conflict", "stale"),
    ("conflict", "none"),
    ("due", "confirm"),
    ("due", "stale"),
    ("due", "none"),
    ("pair", "distinct"),
    ("pair", "conflict"),
    ("pair", "supersede"),
    ("pair", "none"),
)
"""The (class, verdict) pairs of `devops_cli_brain_review_total`, a closed set (#11723). `none` is a
case that got no verdict."""

_TASKS_OF_COMMAND: Final[dict[str, tuple[str, ...]]] = {
    "repair": ("repair",),
    "consolidate": ("consolidate",),
    "evaluate": ("evaluate",),
    "daily": ("repair", "proposals", "consolidate", "evaluate", "review", "daily"),
}
"""The task labels that a command writes to the last success gauge, because `daily` runs the
other five tasks in order."""


@dataclass(frozen=True)
class BrainRunResult:
    """Summary of one `devops roadmap brain` task or daily pipeline run."""

    task: str
    mode: str = "plan"
    result: str = "ok"
    exit_code: int = 0
    deleted_orphans: int = 0
    merged_tools: int = 0
    merged_refs: int = 0
    merged_insights: int = 0
    changed_entries: int = 0
    remaining_shortlists: int = 0
    scored_entries: int = 0
    proposals_accepted: int = 0
    proposals_refused: int = 0
    cases_recorded: int = 0
    step_results: tuple[str, ...] = ()

    @property
    def entries_scored(self) -> int:
        """The count of scored entries under the name of the `brain_daily` result line."""
        return self.scored_entries


class StopMonitor:
    """Tracks SIGTERM signals and deterministic transaction stop counters cleanly."""

    def __init__(self, stop_after_tx: list[int] | None = None) -> None:
        self._remaining = stop_after_tx
        self._stopped = False
        self._prev_handler: Any = None
        self.tx_count = 0

    def __enter__(self) -> StopMonitor:
        """Install a SIGTERM handler when running on the main thread."""
        try:
            self._prev_handler = signal.getsignal(signal.SIGTERM)
            signal.signal(signal.SIGTERM, self._handle_sigterm)
        except ValueError:
            self._prev_handler = None
        return self

    def __exit__(self, *_exc: Any) -> None:
        """Restore previous SIGTERM handler on exit."""
        if self._prev_handler is not None:
            try:
                signal.signal(signal.SIGTERM, self._prev_handler)
            except ValueError:
                pass

    def _handle_sigterm(self, _signum: int, _frame: Any) -> None:
        self._stopped = True

    def record_tx(self) -> bool:
        """Record a completed transaction and return True when the task should stop cleanly."""
        self.tx_count += 1
        if self._remaining is not None and self._remaining:
            self._remaining[0] -= 1
            if self._remaining[0] <= 0:
                self._stopped = True
        return self._stopped

    @property
    def stopped(self) -> bool:
        """Whether a stop signal fired between transactions."""
        return self._stopped


def assert_tier_reachable(tier: Any) -> None:
    """Verify Valkey connectivity via PING before sending any GitHub request."""
    if tier is None:
        return
    ping = getattr(tier, "ping", None)
    if callable(ping):
        ping()
        return
    client = getattr(tier, "client", None)
    execute = getattr(client, "execute", None)
    if callable(execute):
        execute("PING")


def scan_keys(tier: Any, pattern: str) -> list[str]:
    """Scan all keys matching `pattern` from `tier`."""
    if tier is None or not hasattr(tier, "scan"):
        return []
    found: set[str] = set()
    cursor = 0
    while True:
        step = tier.scan(cursor, pattern, _SCAN_COUNT)
        if step is None:
            raise ValkeyError("scan failed while reading brain keys")
        cursor, batch = step
        found.update(batch)
        if cursor == 0:
            return sorted(found)


def watched_write_hash(
    tier: Any,
    key: str,
    fields: Mapping[str, str],
    *,
    ttl_seconds: int = CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
) -> bool:
    """Write `fields` onto `key` and set its TTL in one WATCH/MULTI/EXEC."""

    def decide(_current: bytes | None) -> list[tuple[Any, ...]]:
        return [
            ("HSET", key, *chain.from_iterable(fields.items())),
            ("EXPIRE", key, ttl_seconds),
        ]

    return bool(tier.watch_and_write(key, "schema", decide))


def rename_rebuild(
    tier: Any,
    *,
    temp_key: str,
    target_key: str,
    fields: Mapping[str, str],
    ttl_seconds: int = CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS,
) -> bool:
    """Populate `temp_key` with `fields`, set its TTL, and atomically RENAME onto `target_key`."""
    if not hasattr(tier, "hset") or not hasattr(tier, "rename"):
        return False
    tier.hset(temp_key, fields)
    if hasattr(tier, "expire"):
        tier.expire(temp_key, ttl_seconds)
    return bool(tier.rename(temp_key, target_key))


def audit_change(
    tier: Any,
    repo_ref: RepoRef,
    *,
    task: str,
    kind: str,
    entry_id: str,
    changed_at: datetime | None = None,
) -> None:
    """Emit one ids-only JSON audit log line and increment the change counter."""
    _ = (tier, repo_ref)
    moment = (changed_at or datetime.now(UTC)).isoformat()
    payload = {"task": task, "kind": kind, "id": entry_id, "at": moment}
    logger.info(json.dumps(payload, sort_keys=True))
    emit(BRAIN_ENTRIES_CHANGED_TOTAL, 1, {"task": task, "kind": kind})


def write_run_record(
    tier: Any,
    repo_ref: RepoRef,
    *,
    task: str,
    result: str,
    mode: str,
    cursor: str = "",
    unjudged: int | None = None,
    failed: Iterable[str] | None = None,
    now: datetime | None = None,
) -> None:
    """Write the terminal run record and cursor last in one WATCH/MULTI/EXEC transaction.

    `unjudged` is the count of shortlists that the run left with no judge result (#6596), and
    `failed` holds the ids of the cases of the review whose last call gave no valid reply (#11916).
    A task that has none of them writes no such field.
    """
    if tier is None or not hasattr(tier, "watch_and_write"):
        return
    at = (now or datetime.now(UTC)).isoformat()
    run_key = repo_ref.valkey_key(_RUN_KIND, task)
    fields = {
        "schema": SCHEMA,
        "task": task,
        "result": result,
        "mode": mode,
        "cursor": cursor,
        "updated_at": at,
    }
    if unjudged is not None:
        fields["unjudged"] = str(unjudged)
    if failed is not None:
        fields["failed"] = " ".join(failed)
    watched_write_hash(tier, run_key, fields)


def record_task_metrics(task: str, result: str, *, now: datetime | None = None) -> None:
    """Record task run counter and last-success timestamp gauge. A `planned` result sets the
    timestamp too, because a plan run is a success of the task (#9640)."""
    emit(BRAIN_TASK_RUNS_TOTAL, 1, {"task": task, "result": result})
    if result in ("ok", "partial", "planned"):
        ts = (now or datetime.now(UTC)).timestamp()
        emit(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS, ts, {"task": task})


def prime_brain_task_series(
    repo: str, task: str, *, now: datetime | None = None, start_gauges: bool = True
) -> None:
    """Create the series of the brain task metrics before the first task runs (#9153).

    Each (task, result) pair of `TASK_RESULT_PAIRS` starts its run counter at 0, and the last
    success gauge holds the process start time for each task that the command runs. The gauge
    values go out with the flush of `prime_counter`. With `start_gauges` false, the command starts
    the counters only: a start that cannot reach Valkey must not reset the last success gauge, so
    that `BrainTaskLate` keeps the time since the last success. Each outcome of
    `PROPOSAL_OUTCOMES` starts its proposal counter at 0, so `BrainCapRefusals` reads a series
    before the first refusal at the cap (#10779), and so does each pair of `REVIEW_VERDICTS`.
    """
    _ = repo
    if start_gauges:
        start = (now or datetime.now(UTC)).timestamp()
        for run_task in _TASKS_OF_COMMAND[task]:
            emit(BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS, start, {"task": run_task})
    prime_counter(BRAIN_TASK_RUNS_TOTAL, ({"task": t, "result": r} for t, r in TASK_RESULT_PAIRS))
    prime_counter(BRAIN_PROPOSALS_TOTAL, ({"outcome": o} for o in PROPOSAL_OUTCOMES))
    prime_counter(BRAIN_REVIEW_TOTAL, ({"class": c, "verdict": v} for c, v in REVIEW_VERDICTS))


def count_removed_keys(reason: str, count: int) -> None:
    """Emit `devops_cli_brain_keys_removed_total` when keys are removed."""
    if count > 0:
        emit(BRAIN_KEYS_REMOVED_TOTAL, count, {"reason": reason})


def key_ttl(tier: Any, key: str) -> int | None:
    """Return TTL in seconds for `key`, or None if unavailable."""
    client = getattr(tier, "client", None)
    execute = getattr(client, "execute", None)
    if callable(execute):
        return int(execute("TTL", key))
    raw_ttl = getattr(tier, "ttl", None)
    if callable(raw_ttl):
        return int(raw_ttl(key))
    return None


__all__ = [
    "BrainRunResult",
    "StopMonitor",
    "assert_tier_reachable",
    "audit_change",
    "count_removed_keys",
    "key_ttl",
    "prime_brain_task_series",
    "record_task_metrics",
    "rename_rebuild",
    "scan_keys",
    "watched_write_hash",
    "write_run_record",
]
