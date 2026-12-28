"""The state gauges of the brain endpoint (#9693, decision 11 of #9643).

The brain endpoint reads the hashes of `valkey-roadmap` every 60 s and sets the gauges that show
the size and the health of the brain: the entries by label, the bytes of each hash kind, the
pending proposals and the age of the oldest, the open conflicts, the review queue, and the mode
and the last success of each upkeep task. A batch pod flushes a gauge only for 5 minutes a day, so
these series come from the server, which runs all day (`docs/TELEMETRY.md`).

`collect_state` reads the store and gives the samples. `publish_state` sends them through `emit`.
A cycle that cannot read the store sends nothing, so each gauge keeps its last value, and the loop
goes on with the next cycle. The loop opens no connection of its own: the store client is the one
of `brain_store`.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Final

from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_pending import read_field
from devops_cli.roadmap.brain_store import (
    OWNER_SCOPE,
    entries_of,
    hash_fields,
    is_due,
    known_scopes,
    measure_hashes,
    pending_key,
    store_client,
)
from devops_cli.telemetry.instruments import (
    BRAIN_CONFLICTS_OPEN,
    BRAIN_ENTRIES,
    BRAIN_HASH_BYTES,
    BRAIN_HASH_TOTAL_BYTES,
    BRAIN_PENDING,
    BRAIN_PROPOSAL_OLDEST_AGE_SECONDS,
    BRAIN_REVIEW_QUEUE_DEPTH,
    BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS,
    BRAIN_TASK_MODE,
    Instrument,
    emit,
)

logger = logging.getLogger(__name__)

INTERVAL_SECONDS: Final = 60.0
# The tasks of `devops roadmap brain` that write a `brain-run` record (`brain_audit`).
_TASKS: Final = ("repair", "proposals", "consolidate", "evaluate", "review", "daily")
_SUCCESS_RESULTS: Final = frozenset({"ok", "planned"})

type Sample = tuple[Instrument, float, dict[str, str]]


class StopLoop(Exception):
    """Raised by the wait of a test to end `state_loop`."""


def _when(value: Any) -> datetime | None:
    """The moment that an ISO text holds, or None."""
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _conflict_peers(record: Mapping[str, Any]) -> tuple[str, ...]:
    """The identifiers that `record` names in `conflict_with`."""
    value = record.get("conflict_with")
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value)
    return ()


def _entry_samples(now: datetime) -> list[Sample]:
    labels: Counter[tuple[str, str, str, str, str]] = Counter()
    conflicts: Counter[str] = Counter()
    queue: Counter[str] = Counter()
    kinds: set[str] = set()
    for scope in known_scopes():
        records = entries_of(scope)
        active = {
            name for name, record in records.items() if str(record.get("state", "")) == "active"
        }
        for name, record in records.items():
            kind = str(record.get("kind", ""))
            state = str(record.get("state", ""))
            review_state = str(record.get("review_state", ""))
            labels[
                (
                    kind,
                    state,
                    str(record.get("visibility", "")),
                    str(record.get("origin_class", "")),
                    review_state,
                )
            ] += 1
            kinds.add(kind)
            if state == "active" and any(
                peer in active and peer != name for peer in _conflict_peers(record)
            ):
                conflicts[kind] += 1
            if review_state == "pending_review":
                queue["approval"] += 1
            queue["due"] += is_due(record, now)
    samples: list[Sample] = [
        (
            BRAIN_ENTRIES,
            count,
            {"kind": kind, "state": state, "visibility": vis, "origin": origin, "review_state": rs},
        )
        for (kind, state, vis, origin, rs), count in sorted(labels.items())
    ]
    samples += [(BRAIN_CONFLICTS_OPEN, conflicts[kind], {"kind": kind}) for kind in sorted(kinds)]
    samples += [
        (BRAIN_REVIEW_QUEUE_DEPTH, queue[name], {"class": name}) for name in ("approval", "due")
    ]
    return samples


def _pending_samples(now: datetime) -> list[Sample]:
    """The count and the greatest age of the proposals that wait. The accept step decides no damaged
    record, so it is no backlog (#11885)."""
    samples: list[Sample] = []
    for origin in GateOrigin:
        count, oldest = 0, 0.0
        for scope in known_scopes():
            for name, raw in hash_fields(pending_key(origin, scope)).items():
                field = read_field(name, raw, origin, scope)
                if field.is_damaged:
                    continue
                count += 1
                created = _when(field.record.get("created_at"))
                if created is not None:
                    oldest = max(oldest, (now - created).total_seconds())
        samples.append((BRAIN_PENDING, count, {"origin": origin.value}))
        samples.append((BRAIN_PROPOSAL_OLDEST_AGE_SECONDS, oldest, {"origin": origin.value}))
    return samples


def _byte_samples() -> list[Sample]:
    by_key = measure_hashes(store_client(), known_scopes())
    kinds: Counter[str] = Counter()
    for key, size in by_key.items():
        kinds[_kind_of(key)] += size
    samples: list[Sample] = [
        (BRAIN_HASH_BYTES, size, {"kind": kind}) for kind, size in kinds.items()
    ]
    samples.append((BRAIN_HASH_TOTAL_BYTES, sum(kinds.values()), {}))
    return samples


def _kind_of(key: str) -> str:
    for marker, kind in (
        ("brain-entries", "entries"),
        ("brain-pending-ws", "pending_ws"),
        ("brain-pending-job", "pending_job"),
        ("brain-pending-curator", "pending_curator"),
        ("brain-deny", "deny"),
        ("brain-jobdigest", "jobdigest"),
    ):
        if marker in key:
            return kind
    return "other"


def _task_samples() -> list[Sample]:
    samples: list[Sample] = []
    for task in _TASKS:
        latest: tuple[datetime, str] | None = None
        success: datetime | None = None
        for scope in known_scopes():
            if scope == OWNER_SCOPE:
                continue
            record = hash_fields(RepoRef(scope).valkey_key("brain-run", task))
            moment = _when(_text(record.get("updated_at")))
            if moment is None:
                continue
            if latest is None or moment > latest[0]:
                latest = (moment, _text(record.get("mode")))
            if _text(record.get("result")) in _SUCCESS_RESULTS and (
                success is None or moment > success
            ):
                success = moment
        if latest is not None and latest[1]:
            samples.append((BRAIN_TASK_MODE, 1, {"task": task, "mode": latest[1]}))
        if success is not None:
            samples.append(
                (BRAIN_TASK_LAST_SUCCESS_TIMESTAMP_SECONDS, success.timestamp(), {"task": task})
            )
    return samples


def _text(value: Any) -> str:
    return value.decode("utf-8", "replace") if isinstance(value, bytes) else str(value or "")


def collect_state(*, now: datetime | None = None) -> list[Sample]:
    """The samples of one cycle. A store that does not answer raises `BrainStoreError`."""
    moment = now or datetime.now(UTC)
    return [*_entry_samples(moment), *_pending_samples(moment), *_byte_samples(), *_task_samples()]


def publish_state(*, now: datetime | None = None) -> int:
    """Send the samples of one cycle through `emit` and give their count. A store that fails
    gives 0 and sends nothing, so each gauge keeps its last value."""
    try:
        samples = collect_state(now=now)
    except BrainStoreError as exc:
        logger.warning("The brain state cycle could not read the store: %s", exc)
        return 0
    for instrument, value, attributes in samples:
        emit(instrument, value, attributes)
    return len(samples)


async def state_loop(
    cycle: Callable[[], int] = publish_state,
    *,
    interval: float = INTERVAL_SECONDS,
    wait: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Run `cycle` in a thread, wait `interval`, and repeat. A cycle that raises is logged, and the
    loop goes on. Cancellation or `StopLoop` from `wait` ends it."""
    while True:
        try:
            await asyncio.to_thread(cycle)
        except Exception:
            logger.warning("A brain state cycle failed.", exc_info=True)
        try:
            await wait(interval)
        except StopLoop:
            return
