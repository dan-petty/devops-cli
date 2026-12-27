"""Purge durable project brain entries and restore them from a loopback snapshot (#9701).

- `purge_entry`: removes an entry field, its pending fields, matching `brain-jobdigest:*` entries,
  records a `purged` deny with no TTL, sets `brain-rev` `purged_at`, runs `BGREWRITEAOF` and waits
  until done, runs `BGSAVE SCHEDULE` and waits for a newer save timestamp, and logs one ids-only
  tombstone line (never entry text). A key of another type stays and gets a log line (#11930).
- `restore_entries`: validates `--from` is strictly loopback before any request, reads
  `brain-entries*` and `brain-deny*` hashes from the snapshot, preserves live `purged` denies,
  deletes live entry fields absent from the snapshot or purged, writes each entry of the snapshot as
  it is, with its state and its dates (#11537), through `brain_store.write_entries`, bumps
  `brain-rev` once per scope, and touches no coordination key.
"""

from __future__ import annotations

import ipaddress
import json
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from devops_cli.core import clock
from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_store import (
    OWNER_SCOPE,
    deny_key,
    entries_key,
    hash_fields,
    known_scopes,
    pending_key,
    rev_key,
    store_client,
    write_entries,
)
from devops_cli.valkey.client import ValkeyClient

logger = logging.getLogger("devops_cli.roadmap.brain")

_ALLOWED_SCHEMES = frozenset({"redis", "rediss", "valkey", "valkeys", "http", "https"})
_ENTRIES_PREFIX = "roadmap:v1:brain-entries"
_DENY_PREFIX = "roadmap:v1:brain-deny"
_PENDING_PREFIX = "roadmap:v1:brain-pending-"
_JOBDIGEST_PREFIX = "roadmap:v1:brain-jobdigest:"
_DEFAULT_WAIT_SECONDS = 120.0
_DEFAULT_POLL_INTERVAL = 0.25


@dataclass(frozen=True)
class PurgeResult:
    """Summary of one `brain purge` run (ids and counts only, never entry text)."""

    entry_id: str
    reason: str
    scopes: tuple[str, ...] = ()
    deleted_entries: int = 0
    deleted_pending: int = 0
    rewritten_digests: int = 0
    purged_at: str = ""
    dry_run: bool = False


@dataclass(frozen=True)
class RestoreResult:
    """Summary of one `brain restore-entries` run."""

    scopes: tuple[str, ...] = ()
    restored_entries: int = 0
    deleted_entries: int = 0
    skipped_purged: int = 0
    merged_denies: int = 0
    dry_run: bool = False


def _decode(raw: bytes | str) -> str:
    return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


def _scan_keys(client: ValkeyClient, pattern: str) -> list[str]:
    found: set[str] = set()
    cursor = 0
    while True:
        raw_cursor, batch = client.scan(cursor=cursor, match=pattern)
        for key in batch:
            found.add(_decode(key))
        next_cursor = int(raw_cursor) if isinstance(raw_cursor, (int, bytes, str)) else 0
        if next_cursor == 0:
            return sorted(found)
        cursor = next_cursor


def _keys_of_type(client: ValkeyClient, prefix: str, kind: str) -> list[str]:
    """The keys that start with `prefix` and hold the type `kind`. The store user of the endpoint can
    write another type under the prefix of the pending hashes. A read of such a key fails, and an
    error here would stop the purge between its steps (#11930). So one round trip reads all types,
    and a log line names each other key. It prints no name that a caller could choose."""
    keys = _scan_keys(client, f"{prefix}*")
    found: list[str] = []
    for key, raw in zip(keys, client.pipeline([("TYPE", key) for key in keys]), strict=True):
        held = _decode(raw)
        if held == kind:
            found.append(key)
        elif held != "none":
            shown = key if key in _known_keys() else ""
            line = {"event": "brain_purge_left_out", "prefix": prefix, "key": shown, "type": held}
            logger.warning(json.dumps(line))
    return found


def _known_keys() -> set[str]:
    """The pending keys of each origin and scope that the service holds."""
    return {pending_key(origin, scope) for origin in GateOrigin for scope in known_scopes()}


def _scope_from_key(key: str, prefix: str) -> str:
    if key == prefix:
        return OWNER_SCOPE
    return key.removeprefix(f"{prefix}:").casefold()


def _parse_info(raw: Any) -> dict[str, str]:
    if isinstance(raw, Mapping):
        return {_decode(k): _decode(v) for k, v in raw.items()}
    info: dict[str, str] = {}
    for line in _decode(raw).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        info[k.strip()] = v.strip()
    return info


def _read_persistence_info(client: ValkeyClient) -> dict[str, str]:
    return _parse_info(client.execute("INFO", "persistence"))


def _wait_aof_rewrite(
    client: ValkeyClient,
    *,
    wait_seconds: float,
    poll_interval: float,
    sleep_fn: Callable[[float], None],
) -> None:
    client.execute("BGREWRITEAOF")
    deadline = clock.monotonic() + wait_seconds
    while True:
        info = _read_persistence_info(client)
        status = info.get("aof_last_bgrewrite_status", "ok")
        if status == "err":
            raise BrainStoreError("BGREWRITEAOF failed (aof_last_bgrewrite_status=err)")
        if (
            info.get("aof_rewrite_scheduled", "0") == "0"
            and info.get("aof_rewrite_in_progress", "0") == "0"
            and status == "ok"
        ):
            return
        if clock.monotonic() >= deadline:
            raise BrainStoreError("Timed out waiting for BGREWRITEAOF completion")
        sleep_fn(poll_interval)


def _wait_rdb_save(
    client: ValkeyClient,
    *,
    before_save: int,
    wait_seconds: float,
    poll_interval: float,
    sleep_fn: Callable[[float], None],
) -> None:
    client.execute("BGSAVE", "SCHEDULE")
    deadline = clock.monotonic() + wait_seconds
    while True:
        info = _read_persistence_info(client)
        status = info.get("rdb_last_bgsave_status", "ok")
        if status == "err":
            raise BrainStoreError("BGSAVE failed (rdb_last_bgsave_status=err)")
        last_save = int(info.get("rdb_last_save_time", "0") or 0)
        if (
            info.get("rdb_bgsave_in_progress", "0") == "0"
            and status == "ok"
            and last_save > before_save
        ):
            return
        if clock.monotonic() >= deadline:
            raise BrainStoreError("Timed out waiting for BGSAVE SCHEDULE completion")
        sleep_fn(poll_interval)


def _strip_entry_from_digest(raw_value: str, entry_id: str) -> str | None:
    """Return rewritten digest with `entry_id` removed, or `None` when unchanged."""
    if entry_id not in raw_value:
        return None
    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError:
        kept_lines = [line for line in raw_value.splitlines() if entry_id not in line]
        return "\n".join(kept_lines)
    if isinstance(parsed, dict) and isinstance(parsed.get("entries"), list):
        filtered = [
            item
            for item in parsed["entries"]
            if entry_id not in (json.dumps(item) if not isinstance(item, str) else item)
        ]
        if len(filtered) != len(parsed["entries"]):
            updated = dict(parsed)
            updated["entries"] = filtered
            return json.dumps(updated)
    if isinstance(parsed, list):
        filtered = [
            item
            for item in parsed
            if entry_id not in (json.dumps(item) if not isinstance(item, str) else item)
        ]
        if len(filtered) != len(parsed):
            return json.dumps(filtered)
    kept_lines = [line for line in raw_value.splitlines() if entry_id not in line]
    return "\n".join(kept_lines)


def _delete_pending_copies(client: ValkeyClient, entry_id: str) -> int:
    """Delete each pending field that has the id or names the entry. A value that is no record names
    none, and an error here would stop the purge between its steps (#11904)."""
    deleted = 0
    for key in _keys_of_type(client, _PENDING_PREFIX, "hash"):
        fields = hash_fields(key, client=client)
        to_delete: list[str] = []
        for field_name, raw_val in fields.items():
            if field_name == entry_id:
                to_delete.append(field_name)
                continue
            try:
                payload = json.loads(_decode(raw_val))
            except ValueError, RecursionError:
                continue
            if not isinstance(payload, dict):
                continue
            if payload.get("identifier") == entry_id or payload.get("id") == entry_id:
                to_delete.append(field_name)
        if to_delete:
            deleted += int(client.hdel(key, *to_delete))
    return deleted


def _rewrite_matching_digests(client: ValkeyClient, entry_id: str) -> int:
    rewritten = 0
    for key in _keys_of_type(client, _JOBDIGEST_PREFIX, "string"):
        raw = client.get(key)
        if raw is None:
            continue
        updated = _strip_entry_from_digest(_decode(raw), entry_id)
        # `KEEPTTL` keeps the end of the digest, and `XX` writes no key that ended after the read.
        if updated is not None and client.execute("SET", key, updated, "XX", "KEEPTTL"):
            rewritten += 1
    return rewritten


def purge_entry(
    entry_id: str,
    *,
    reason: str,
    client: ValkeyClient | None = None,
    now: datetime | None = None,
    dry_run: bool = False,
    wait_seconds: float = _DEFAULT_WAIT_SECONDS,
    poll_interval: float = _DEFAULT_POLL_INTERVAL,
    sleep_fn: Callable[[float], None] | None = None,
) -> PurgeResult:
    """Purge one durable brain entry, its copies, digests, deny marker, and persistence files."""
    if not entry_id or not reason:
        raise ValidationError("entry_id and reason must be non-empty", field="entry_id")
    if dry_run:
        return PurgeResult(entry_id=entry_id, reason=reason, dry_run=True)

    active = client or store_client()
    moment = now or datetime.now(UTC)
    purged_at = moment.isoformat()
    sleeper = sleep_fn or clock.sleep

    deleted_entries = 0
    affected_scopes: list[str] = []
    for key in _keys_of_type(active, _ENTRIES_PREFIX, "hash"):
        removed = int(active.hdel(key, entry_id))
        if removed > 0:
            deleted_entries += removed
            affected_scopes.append(_scope_from_key(key, _ENTRIES_PREFIX))

    deleted_pending = _delete_pending_copies(active, entry_id)
    rewritten_digests = _rewrite_matching_digests(active, entry_id)

    deny_scopes = tuple(dict.fromkeys(affected_scopes)) or (OWNER_SCOPE,)
    deny_payload = json.dumps({"reason": "purged", "rev": ""})
    for scope in deny_scopes:
        active.execute("HSET", deny_key(scope), entry_id, deny_payload)
    active.execute("HSET", rev_key(), "purged_at", purged_at)
    for scope in affected_scopes:
        active.execute("HINCRBY", rev_key(), scope, 1)

    before_save = int(_read_persistence_info(active).get("rdb_last_save_time", "0") or 0)
    _wait_aof_rewrite(
        active, wait_seconds=wait_seconds, poll_interval=poll_interval, sleep_fn=sleeper
    )
    _wait_rdb_save(
        active,
        before_save=before_save,
        wait_seconds=wait_seconds,
        poll_interval=poll_interval,
        sleep_fn=sleeper,
    )

    logger.info(
        "brain_purge tombstone id=%s reason=%s scopes=%s deleted_entries=%d deleted_pending=%d rewritten_digests=%d purged_at=%s",
        entry_id,
        reason,
        ",".join(deny_scopes),
        deleted_entries,
        deleted_pending,
        rewritten_digests,
        purged_at,
    )
    return PurgeResult(
        entry_id=entry_id,
        reason=reason,
        scopes=deny_scopes,
        deleted_entries=deleted_entries,
        deleted_pending=deleted_pending,
        rewritten_digests=rewritten_digests,
        purged_at=purged_at,
    )


def _is_loopback_host(host: str) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_loopback_url(url: str) -> None:
    """Refuse any snapshot URL whose host is not loopback before making any request."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme not in _ALLOWED_SCHEMES or not _is_loopback_host(host):
        raise ValidationError(
            f"restore-entries refuses non-loopback snapshot URL host {host!r}",
            field="from",
        )


def _open_snapshot_client(url: str) -> ValkeyClient:
    from devops_cli.valkey.client import ValkeyClient as RealValkeyClient
    from devops_cli.valkey.endpoint import ValkeyEndpoint

    parsed = urlsplit(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 6379
    db_text = parsed.path.lstrip("/")
    db = int(db_text) if db_text.isdigit() else 0
    return RealValkeyClient(
        ValkeyEndpoint(scheme=parsed.scheme or "redis", host=host, port=port, db=db)
    )


def _purged_ids(deny_fields: Mapping[str, str]) -> set[str]:
    purged: set[str] = set()
    for ident, raw in deny_fields.items():
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if data.get("reason") == "purged":
            purged.add(ident)
    return purged


def _restore_scope_entries(
    live: ValkeyClient,
    scope: str,
    snap_entries: Mapping[str, dict[str, Any]],
    purged: set[str],
) -> tuple[int, int, int]:
    """Synchronize live entries of `scope` to `snap_entries`, excluding `purged` identifiers. The
    writer function takes a pending field for each entry. It holds only ids, and the entry is the
    record of the snapshot. A live field that starts `_` (the canary) is no entry and stays."""
    live_key = entries_key(scope)
    live_fields = hash_fields(live_key, client=live)
    to_keep = {ident: rec for ident, rec in snap_entries.items() if ident not in purged}
    skipped_purged = len(snap_entries) - len(to_keep)

    stale_fields = [
        ident for ident in live_fields if ident not in to_keep and not ident.startswith("_")
    ]
    deleted_count = int(live.hdel(live_key, *stale_fields)) if stale_fields else 0

    if not to_keep:
        return 0, deleted_count, skipped_purged

    wait_key = pending_key(GateOrigin.CURATOR, scope)
    batch: list[dict[str, Any]] = []
    for ident in sorted(to_keep):
        pid = f"restore:{ident}"
        pending = {
            "id": pid,
            "identifier": ident,
            "op": "add",
            "origin_class": GateOrigin.CURATOR.value,
            "scope": scope,
        }
        live.execute("HSET", wait_key, pid, json.dumps(pending))
        batch.append(pending)

    outcomes = write_entries(batch, snapshot=to_keep)
    restored = sum(1 for item in outcomes if item.status == "written")
    return restored, deleted_count, skipped_purged


def restore_entries(
    from_url: str,
    *,
    live_client: ValkeyClient | None = None,
    snapshot_client: ValkeyClient | None = None,
    dry_run: bool = False,
) -> RestoreResult:
    """Restore `brain-entries*` and `brain-deny*` from a loopback snapshot, touching no other key."""
    validate_loopback_url(from_url)
    if dry_run:
        return RestoreResult(dry_run=True)

    live = live_client or store_client()
    snap = snapshot_client or _open_snapshot_client(from_url)

    snap_denies: dict[str, dict[str, str]] = {}
    for key in _scan_keys(snap, f"{_DENY_PREFIX}*"):
        scope = _scope_from_key(key, _DENY_PREFIX)
        snap_denies[scope] = {k: _decode(v) for k, v in hash_fields(key, client=snap).items()}

    live_denies: dict[str, dict[str, str]] = {}
    for key in _scan_keys(live, f"{_DENY_PREFIX}*"):
        scope = _scope_from_key(key, _DENY_PREFIX)
        live_denies[scope] = {k: _decode(v) for k, v in hash_fields(key, client=live).items()}

    merged_denies = 0
    all_deny_scopes = sorted(set(snap_denies) | set(live_denies))
    for scope in all_deny_scopes:
        existing = live_denies.get(scope, {})
        for ident, payload in snap_denies.get(scope, {}).items():
            if ident in existing:
                continue
            live.execute("HSET", deny_key(scope), ident, payload)
            existing[ident] = payload
            merged_denies += 1
        live_denies[scope] = existing

    restored_total = 0
    deleted_total = 0
    skipped_total = 0
    touched_scopes: list[str] = []
    for key in _scan_keys(snap, f"{_ENTRIES_PREFIX}*"):
        scope = _scope_from_key(key, _ENTRIES_PREFIX)
        raw_entries = hash_fields(key, client=snap)
        parsed_entries = {
            ident: json.loads(_decode(val))
            for ident, val in raw_entries.items()
            if not ident.startswith("_")
        }
        purged = _purged_ids(live_denies.get(scope, {}))
        restored, deleted, skipped = _restore_scope_entries(live, scope, parsed_entries, purged)
        restored_total += restored
        deleted_total += deleted
        skipped_total += skipped
        touched_scopes.append(scope)

    return RestoreResult(
        scopes=tuple(touched_scopes),
        restored_entries=restored_total,
        deleted_entries=deleted_total,
        skipped_purged=skipped_total,
        merged_denies=merged_denies,
    )


__all__ = [
    "PurgeResult",
    "RestoreResult",
    "purge_entry",
    "restore_entries",
    "validate_loopback_url",
]
