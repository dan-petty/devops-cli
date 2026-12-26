"""Valkey-backed roadmap state stores with cache fallback and coordination fail-closed (#4565).

Each repository's state keys live under `roadmap:v1:<kind>:<owner>/<name>` (`RepoRef.valkey_key`),
classified per ADR 0047:

- Cache keys (`sched`, `intake`, `release`): when `valkey-roadmap` answers, local files are neither
  read nor written. On `ValkeyError`, the store logs a warning and falls back to the local file
  under the repository data directory so the round continues. With no `roadmap.state.url` (such as
  a workstation `devops roadmap run`), local files are used directly.
- Coordination key (`failures`): when `valkey-roadmap` is configured, reads and writes fail closed
  with `SharedStateUnavailableError` (exit 75) and never fall back to local files. With no
  `roadmap.state.url`, `FailureLedger` keeps its entries in memory, `ConsecutiveFailures` uses its
  local file, and nothing exits 75.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

from pydantic import AwareDatetime, Field, TypeAdapter
from pydantic import ValidationError as MalformedRecordError

from devops_cli.exceptions import RoadmapRunError
from devops_cli.exceptions.valkey import ValkeyError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.output.file_writer import write_json_file
from devops_cli.roadmap.intake.intake import IntakeRecord
from devops_cli.roadmap.release_comments import ReleaseFlags, ReleaseLedger
from devops_cli.roadmap.shared_state import _fails_closed
from devops_cli.valkey.cache import roadmap_state_tier
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger(__name__)

_LOCAL_SCHEDULE_LOCK = threading.Lock()
_ScheduleAdapter = TypeAdapter(dict[str, datetime])
RELEASE_RETENTION_DAYS = 90


def active_state_client(client: ValkeyClient | None = None) -> ValkeyClient | None:
    """Return `client` when explicitly given, else the process `roadmap_state_tier()` client, or
    None when `roadmap.state.url` is unset."""
    if client is not None:
        return client
    tier = roadmap_state_tier()
    return None if tier is None else tier.client


def _repo_key(repo: str, kind: str) -> str:
    return RepoRef(repo).valkey_key(kind)


def _decode_str(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _as_hash_dict(raw: Any) -> dict[str, str]:
    """Normalize a Valkey `HGETALL` reply (dict or alternating list) into `dict[str, str]`."""
    if isinstance(raw, Mapping):
        return {_decode_str(k): _decode_str(v) for k, v in raw.items()}
    if isinstance(raw, (list, tuple)):
        result: dict[str, str] = {}
        it = iter(raw)
        for k, v in zip(it, it, strict=False):
            result[_decode_str(k)] = _decode_str(v)
        return result
    return {}


def _read_local_schedule(path: Path) -> dict[str, datetime]:
    if not path.is_file():
        return {}
    try:
        stamps = _ScheduleAdapter.validate_json(path.read_text(encoding="utf-8"), strict=True)
    except (OSError, MalformedRecordError) as exc:
        reason = str(exc).splitlines()[0][:200]
        raise RoadmapRunError(
            MESSAGES.roadmap.run_schedule_unreadable.format(path=path, reason=reason),
            details={"path": str(path)},
        ) from exc
    return {job: at if at.tzinfo else at.replace(tzinfo=UTC) for job, at in stamps.items()}


def _write_local_schedule(path: Path, schedule: Mapping[str, datetime]) -> None:
    payload = {job: dt.isoformat() for job, dt in schedule.items()}
    write_json_file(path, payload, indent=2, atomic=True)


def _read_local_intake_record(path: Path) -> IntakeRecord:
    if not path.exists():
        return IntakeRecord()
    try:
        return IntakeRecord.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, MalformedRecordError) as exc:
        reason = str(exc).splitlines()[0][:200]
        raise RoadmapRunError(
            MESSAGES.roadmap.run_intake_record_unreadable.format(path=path, reason=reason),
            details={"path": str(path)},
        ) from exc


def _write_local_intake_record(path: Path, record: IntakeRecord) -> None:
    write_json_file(path, record.model_dump(mode="json"), indent=2, atomic=True)


def read_intake_record(path: Path) -> IntakeRecord:
    """Read an `IntakeRecord` from a local file (`intake.json`), empty when missing (#4565)."""
    return _read_local_intake_record(path)


class ScheduleStore:
    """Cache-key store for per-repository row last-success timestamps (`roadmap:v1:sched:<repo>`)."""

    def __init__(self, client: ValkeyClient | None = None) -> None:
        self._client = client

    def read(self, repo: str, local_path: Path) -> dict[str, datetime]:
        """Read row last-success timestamps from Valkey, falling back to `local_path` on outage
        or when `roadmap.state.url` is unset. Invalid or missing fields are skipped as misses."""
        client = active_state_client(self._client)
        if client is not None:
            key = _repo_key(repo, "sched")
            try:
                raw = _as_hash_dict(client.execute("HGETALL", key))
            except ValkeyError as exc:
                logger.warning(
                    "Schedule read from Valkey failed for %s (%s); using local file.", repo, exc
                )
            else:
                parsed: dict[str, datetime] = {}
                for row, stamp in raw.items():
                    try:
                        dt = datetime.fromisoformat(stamp)
                    except ValueError:
                        continue
                    parsed[row] = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
                return parsed
        return _read_local_schedule(local_path)

    def record_success(self, repo: str, row: str, at: datetime, local_path: Path) -> None:
        """Record `at` as `row`'s last success via one `HSET`, falling back to `local_path`."""
        client = active_state_client(self._client)
        if client is not None:
            key = _repo_key(repo, "sched")
            try:
                client.execute("HSET", key, row, at.isoformat())
            except ValkeyError as exc:
                logger.warning(
                    "Schedule write to Valkey failed for %s (%s); using local file.", repo, exc
                )
            else:
                return
        with _LOCAL_SCHEDULE_LOCK:
            schedule = _read_local_schedule(local_path)
            schedule[row] = at
            _write_local_schedule(local_path, schedule)


class IntakeRecordStore:
    """Cache-key store for per-repository `IntakeRecord` JSON (`roadmap:v1:intake:<repo>`)."""

    def __init__(self, client: ValkeyClient | None = None) -> None:
        self._client = client

    def read(self, repo: str, local_path: Path) -> IntakeRecord:
        """Read `IntakeRecord` from Valkey, falling back to `local_path` on outage or unset URL."""
        client = active_state_client(self._client)
        if client is not None:
            key = _repo_key(repo, "intake")
            try:
                raw = client.get(key)
            except ValkeyError as exc:
                logger.warning(
                    "Intake record read from Valkey failed for %s (%s); using local file.",
                    repo,
                    exc,
                )
            else:
                if raw is None:
                    return IntakeRecord()
                try:
                    return IntakeRecord.model_validate_json(raw)
                except MalformedRecordError:
                    logger.warning(
                        "Malformed intake record in Valkey for %s; treating as empty.", repo
                    )
                    return IntakeRecord()
        return _read_local_intake_record(local_path)

    def write(self, repo: str, record: IntakeRecord, local_path: Path) -> None:
        """Write the whole `IntakeRecord` as one JSON `SET`, falling back to `local_path`."""
        client = active_state_client(self._client)
        if client is not None:
            key = _repo_key(repo, "intake")
            try:
                client.set(key, record.model_dump_json())
            except ValkeyError as exc:
                logger.warning(
                    "Intake record write to Valkey failed for %s (%s); using local file.", repo, exc
                )
            else:
                return
        _write_local_intake_record(local_path, record)


class ReleaseLedgerStore:
    """Cache-key store for per-repository release flags (`roadmap:v1:release:<repo>`).

    Each tag stores `<tag>:released`, `<tag>:live`, and `<tag>:at`. On write, any tag older than
    90 days is pruned with `HDEL`.
    """

    def __init__(self, client: ValkeyClient | None = None) -> None:
        self._client = client

    @staticmethod
    def _parse_hash(raw: Mapping[str, str]) -> ReleaseLedger:
        grouped: dict[str, dict[str, str]] = {}
        for field, value in raw.items():
            tag, sep, prop = field.rpartition(":")
            if not sep or prop not in ("released", "live", "at") or not tag:
                continue
            grouped.setdefault(tag, {})[prop] = value
        releases: dict[str, ReleaseFlags] = {}
        for tag, props in grouped.items():
            at: datetime | None = None
            raw_at = props.get("at")
            if raw_at:
                try:
                    dt = datetime.fromisoformat(raw_at)
                    at = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
                except ValueError:
                    at = None
            releases[tag] = ReleaseFlags(
                released=props.get("released") in ("1", "true", "True"),
                live=props.get("live") in ("1", "true", "True"),
                at=at,
            )
        return ReleaseLedger(releases=releases)

    def read(self, repo: str, local_path: Path) -> ReleaseLedger:
        """Read `ReleaseLedger` from Valkey, falling back to `local_path` on outage or unset URL."""
        client = active_state_client(self._client)
        if client is not None:
            key = _repo_key(repo, "release")
            try:
                raw = _as_hash_dict(client.execute("HGETALL", key))
            except ValkeyError as exc:
                logger.warning(
                    "Release ledger read from Valkey failed for %s (%s); using local file.",
                    repo,
                    exc,
                )
            else:
                return self._parse_hash(raw)
        return ReleaseLedger.read(local_path)

    def _write_valkey(
        self,
        client: ValkeyClient,
        key: str,
        ledger: ReleaseLedger,
        *,
        now: datetime,
        cutoff: datetime,
    ) -> None:
        existing = self._parse_hash(_as_hash_dict(client.execute("HGETALL", key)))
        expired_tags = {
            tag
            for tag, flags in existing.releases.items()
            if flags.at is not None and flags.at < cutoff
        }
        to_set: list[str] = []
        for tag, flags in ledger.releases.items():
            written_at = flags.at or now
            if written_at < cutoff:
                expired_tags.add(tag)
                continue
            expired_tags.discard(tag)
            to_set.extend(
                (
                    f"{tag}:released",
                    "1" if flags.released else "0",
                    f"{tag}:live",
                    "1" if flags.live else "0",
                    f"{tag}:at",
                    written_at.isoformat(),
                )
            )
        if to_set:
            client.execute("HSET", key, *to_set)
        if expired_tags:
            del_fields = [
                field
                for tag in sorted(expired_tags)
                for field in (f"{tag}:released", f"{tag}:live", f"{tag}:at")
            ]
            client.execute("HDEL", key, *del_fields)

    def write(
        self,
        repo: str,
        ledger: ReleaseLedger,
        local_path: Path,
        *,
        now: datetime,
    ) -> None:
        """Write release flags to Valkey with `<tag>:released`, `<tag>:live`, `<tag>:at` and
        prune any tag older than 90 days via `HDEL`."""
        cutoff = now - timedelta(days=RELEASE_RETENTION_DAYS)
        client = active_state_client(self._client)
        if client is not None:
            key = _repo_key(repo, "release")
            try:
                self._write_valkey(client, key, ledger, now=now, cutoff=cutoff)
            except ValkeyError as exc:
                logger.warning(
                    "Release ledger write to Valkey failed for %s (%s); using local file.",
                    repo,
                    exc,
                )
            else:
                return
        pruned = ReleaseLedger(
            releases={
                tag: ReleaseFlags(released=f.released, live=f.live, at=f.at or now)
                for tag, f in ledger.releases.items()
                if (f.at or now) >= cutoff
            }
        )
        pruned.write(local_path)


def failure_entry_prefix(row: str, item: int | None = None) -> str:
    """Hash field prefix for a failure entry: `<row>` or `<row>:<item>`."""
    return row if item is None else f"{row}:{item}"


def read_failure_entry(
    client: ValkeyClient, repo: str, row: str, item: int | None = None
) -> tuple[int, str | None, list[str], datetime | None]:
    """Read `(rounds, digest, causes, retry_at)` for `(row, item)` from `roadmap:v1:failures:<repo>`."""
    key = _repo_key(repo, "failures")
    prefix = failure_entry_prefix(row, item)
    with _fails_closed("the failure ledger"):
        raw = _as_hash_dict(client.execute("HGETALL", key))
    raw_count = raw.get(prefix)
    if raw_count is None:
        return 0, None, [], None
    try:
        rounds = int(raw_count)
    except ValueError:
        rounds = 0
    digest = raw.get(f"{prefix}:key")
    causes: list[str] = []
    raw_causes = raw.get(f"{prefix}:causes")
    if raw_causes:
        try:
            loaded = json.loads(raw_causes)
            if isinstance(loaded, list):
                causes = [str(c) for c in loaded]
        except json.JSONDecodeError:
            causes = []
    if not causes and (single_cause := raw.get(f"{prefix}:cause")):
        causes = [single_cause]
    retry_at: datetime | None = None
    raw_retry = raw.get(f"{prefix}:retry")
    if raw_retry:
        try:
            dt = datetime.fromisoformat(raw_retry)
            retry_at = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            retry_at = None
    return rounds, digest, causes, retry_at


def record_failure_entry(
    client: ValkeyClient,
    repo: str,
    row: str,
    *,
    current: str,
    cause: str,
    limit: int,
    retry_at: datetime | None,
    reset_count: bool,
    causes: list[str],
    item: int | None = None,
) -> int:
    """Increment (via `HINCRBY`) or reset a failure entry in `roadmap:v1:failures:<repo>`."""
    key = _repo_key(repo, "failures")
    prefix = failure_entry_prefix(row, item)
    with _fails_closed("the failure ledger"):
        if reset_count:
            client.execute("HSET", key, prefix, "1")
            rounds = 1
        else:
            rounds = int(client.execute("HINCRBY", key, prefix, 1))
        fields: list[str] = [
            f"{prefix}:key",
            current,
            f"{prefix}:cause",
            cause,
            f"{prefix}:causes",
            json.dumps(causes[-limit:]),
        ]
        if retry_at is not None:
            fields.extend((f"{prefix}:retry", retry_at.isoformat()))
        client.execute("HSET", key, *fields)
        if retry_at is None:
            client.execute("HDEL", key, f"{prefix}:retry")
    return rounds


def clear_failure_entry(client: ValkeyClient, repo: str, row: str, item: int | None = None) -> bool:
    """Delete only the fields of `(row, item)` from `roadmap:v1:failures:<repo>` via `HDEL`."""
    key = _repo_key(repo, "failures")
    prefix = failure_entry_prefix(row, item)
    with _fails_closed("the failure ledger"):
        deleted = client.execute(
            "HDEL",
            key,
            prefix,
            f"{prefix}:key",
            f"{prefix}:cause",
            f"{prefix}:causes",
            f"{prefix}:retry",
        )
    return bool(deleted)


@dataclass(frozen=True)
class ConsecutiveFailure:
    """The stops in a row of the implement Jobs of one repository: their class and their count, the
    time of the last one, the time when a hold of the implement lane began, and the digest of the
    runner image of the last one (#11389). A record of an earlier release holds the class and the
    count only."""

    failure_class: Annotated[str, Field(alias="class")]
    count: int
    last_at: AwareDatetime | None = None
    hold_since: AwareDatetime | None = None
    job_digest: str = ""


_ConsecutiveAdapter = TypeAdapter(ConsecutiveFailure)


def read_consecutive_failure(client: ValkeyClient, repo: str) -> ConsecutiveFailure | None:
    """Read field `consecutive` of `roadmap:v1:failures:<repo>`, or None for a field that is absent
    or is no such record."""
    key = _repo_key(repo, "failures")
    with _fails_closed("the consecutive failures ledger"):
        raw = client.execute("HGET", key, "consecutive")
    if raw is None:
        return None
    try:
        return _ConsecutiveAdapter.validate_json(_decode_str(raw))
    except MalformedRecordError:
        return None


def write_consecutive_failure(client: ValkeyClient, repo: str, record: ConsecutiveFailure) -> None:
    """Write `record` into field `consecutive` of `roadmap:v1:failures:<repo>`."""
    key = _repo_key(repo, "failures")
    payload = _ConsecutiveAdapter.dump_json(record, by_alias=True, exclude_none=True).decode()
    with _fails_closed("the consecutive failures ledger"):
        client.execute("HSET", key, "consecutive", payload)


def clear_consecutive_failure(client: ValkeyClient, repo: str) -> None:
    """Delete field `consecutive` from `roadmap:v1:failures:<repo>`."""
    key = _repo_key(repo, "failures")
    with _fails_closed("the consecutive failures ledger"):
        client.execute("HDEL", key, "consecutive")


__all__ = [
    "RELEASE_RETENTION_DAYS",
    "ConsecutiveFailure",
    "IntakeRecordStore",
    "ReleaseLedgerStore",
    "ScheduleStore",
    "active_state_client",
    "clear_consecutive_failure",
    "clear_failure_entry",
    "failure_entry_prefix",
    "read_consecutive_failure",
    "read_failure_entry",
    "read_intake_record",
    "record_failure_entry",
    "write_consecutive_failure",
]
