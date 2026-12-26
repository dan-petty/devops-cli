"""Tests for `devops roadmap brain restore-entries` (#9701)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_purge import restore_entries, validate_loopback_url
from devops_cli.roadmap.brain_store import (
    OWNER_SCOPE,
    deny_key,
    entries_key,
    entries_of,
    expire_entries,
    pending_key,
    rev_key,
    write_canary,
)
from devops_cli.valkey.client import ValkeyClient
from tests.support.fakes.valkey import valkey_client_on

_NOW = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)
_REPO = "acme/widgets"


def _snapshot_record(state: str, **changes: Any) -> dict[str, Any]:
    """An entry of a job as the writer function and the lifecycle leave it, with the lifecycle
    `state`."""
    changed = (_NOW - timedelta(days=10)).isoformat()
    record: dict[str, Any] = {
        "schema": 1,
        "identifier": f"{state}-1",
        "rev": "r1",
        "kind": "lesson",
        "title": "Run the tests in shards",
        "body": "One run of all tests takes too much memory.",
        "scope": _REPO,
        "visibility": "private",
        "gate_private": True,
        "review_state": "pending_review",
        "links": [{"ref": "gh:acme/widgets#7", "checked": False}],
        "origin_class": "job",
        "provenance": {"client": "job", "adapter": "devops-cli"},
        "marks": ["action"],
        "state": state,
        "topic": "check:tests",
        "variants": [{"rev": "r1", "body": "One run", "runs": ["run-1", "run-2"]}],
        "created_at": (_NOW - timedelta(days=90)).isoformat(),
        "valid_from": (_NOW - timedelta(days=90)).isoformat(),
        "updated_at": changed,
    }
    if state != "active":
        record["invalid_at"] = changed
    return record | changes


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> ValkeyClient:
    """The live store, empty, which is also the store of the writer function."""
    client = valkey_client_on(FakeServer(server_type="valkey"))
    monkeypatch.setattr("devops_cli.roadmap.brain_store.store_client", lambda: client)
    return client


@pytest.fixture
def snap() -> ValkeyClient:
    """The store of the snapshot, empty."""
    return valkey_client_on(FakeServer(server_type="valkey"))


def _hold(client: ValkeyClient, record: dict[str, Any]) -> None:
    """Put `record` in the entries hash of its scope."""
    key = entries_key(record["scope"])
    client.execute("HSET", key, record["identifier"], json.dumps(record))


def _restore(live: ValkeyClient, snap: ValkeyClient) -> int:
    """Restore the entries of `snap`, and give the number of the restored entries."""
    result = restore_entries("redis://127.0.0.1:6379/0", live_client=live, snapshot_client=snap)
    return result.restored_entries


@pytest.mark.parametrize("state", ["active", "stale", "retired"])
@pytest.mark.parametrize("held", ["empty", "healthy", "damaged"])
def test_a_restored_entry_is_the_record_of_the_snapshot(
    live: ValkeyClient, snap: ValkeyClient, state: str, held: str
) -> None:
    """Each field of the entry stays, the state, the dates, the variants, the topic and the origin
    class too, on an empty store and on a store that holds the entry (#11537). A field that only
    the damaged entry holds goes."""
    record = _snapshot_record(state)
    _hold(snap, record)
    if held == "healthy":
        _hold(live, record)
    if held == "damaged":
        wrong = {"body": "?", "state": "retired", "invalid_at": "2020-01-01T00:00:00+00:00"}
        _hold(live, record | wrong | {"recorded_in": "docs/wrong.md"})

    restored = _restore(live, snap)

    entries = entries_of(_REPO, client=live)
    waiting = live.execute("EXISTS", pending_key(GateOrigin.CURATOR, _REPO))
    assert (restored, entries, waiting) == (1, {record["identifier"]: record}, 0)
    assert live.execute("HGET", rev_key(), _REPO) == "1"


def test_a_restore_keeps_the_canary_and_deletes_an_entry_that_the_snapshot_lacks(
    live: ValkeyClient, snap: ValkeyClient
) -> None:
    """A field that starts `_` is no entry, so a restore neither deletes nor counts it (#11564). An
    entry whose name holds `_canary` in the middle is one. The snapshot has no hash for the scope of
    the repository, so the entry there stays."""
    write_canary(snap, _NOW - timedelta(days=1))
    write_canary(live, _NOW)
    live.execute("HSET", entries_key(OWNER_SCOPE), "_other", "1")
    _hold(live, _snapshot_record("active", scope=OWNER_SCOPE, identifier="watch_canary"))
    other_scope = _snapshot_record("active")
    _hold(live, other_scope)
    canary = live.execute("HGET", entries_key(OWNER_SCOPE), "_canary")

    result = restore_entries("redis://127.0.0.1:6379/0", live_client=live, snapshot_client=snap)

    held = live.execute("HGETALL", entries_key(OWNER_SCOPE))
    assert (result.restored_entries, result.deleted_entries) == (0, 1)
    assert held == ["_canary", canary, "_other", "1"]
    assert entries_of(_REPO, client=live) == {other_scope["identifier"]: other_scope}


def test_a_restore_keeps_a_field_and_a_schema_that_this_release_does_not_name(
    live: ValkeyClient, snap: ValkeyClient
) -> None:
    record = _snapshot_record("active", schema=2, x_future={"a": 1}, review_state="refused")
    _hold(snap, record)

    _restore(live, snap)

    assert entries_of(_REPO, client=live) == {record["identifier"]: record}


def test_a_restore_starts_the_lifecycle_of_an_entry_from_its_dates_in_the_snapshot(
    live: ValkeyClient, snap: ValkeyClient
) -> None:
    """An entry that was stale for 60 days and one that was retired for 30 days at the time of the
    snapshot leave with the next expiry. The restore starts no new period."""
    old = (_NOW - timedelta(days=60)).isoformat()
    _hold(snap, _snapshot_record("stale", invalid_at=old))
    _hold(snap, _snapshot_record("retired", updated_at=old))
    _restore(live, snap)

    expired = expire_entries(live, _REPO, _NOW, max_changes=10)

    assert (expired.retired, expired.deleted) == (1, 1)


def test_a_restore_puts_an_entry_in_the_scope_of_its_hash_in_the_snapshot(
    live: ValkeyClient, snap: ValkeyClient
) -> None:
    """The entry moved to the owner scope after the snapshot. The restore puts it back, and one
    hash holds it."""
    record = _snapshot_record("active")
    _hold(snap, record)
    _hold(live, record | {"scope": "owner"})

    restored = _restore(live, snap)

    assert (restored, entries_of(_REPO, client=live), entries_of("owner", client=live)) == (
        1,
        {record["identifier"]: record},
        {},
    )


def test_restore_refuses_non_loopback_url_with_zero_requests() -> None:
    """Non-loopback `--from` raises `ValidationError` before connecting."""
    with pytest.raises(ValidationError, match="non-loopback"):
        validate_loopback_url("redis://example.com:6379/0")
    with pytest.raises(ValidationError, match="non-loopback"):
        restore_entries("redis://10.0.0.5:6379/0")


def test_restore_dry_run_makes_no_requests() -> None:
    """`dry_run=True` returns immediately for a valid loopback URL."""
    res = restore_entries("redis://127.0.0.1:6379/0", dry_run=True)
    assert res.dry_run is True
    assert res.restored_entries == 0


def test_restore_syncs_snapshot_keeps_purged_denies_and_leaves_coordination_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Live entries match snapshot minus purged ids, rev bumps once, coordination keys stay."""
    live = valkey_client_on(FakeServer(server_type="valkey"))
    snap = valkey_client_on(FakeServer(server_type="valkey"))
    monkeypatch.setattr("devops_cli.roadmap.brain_store.store_client", lambda: live)

    scope = "owner"
    live.set("roadmap:v1:sentinel", "1")
    live.set("roadmap:v1:halt:123", "halted")
    live.execute("HSET", deny_key(scope), "purged-1", json.dumps({"reason": "purged", "rev": ""}))
    live.execute(
        "HSET",
        entries_key(scope),
        "stale-live",
        json.dumps({"identifier": "stale-live", "title": "Old"}),
    )

    snap.execute(
        "HSET",
        entries_key(scope),
        "keep-1",
        json.dumps(
            {
                "identifier": "keep-1",
                "scope": scope,
                "kind": "lesson",
                "title": "Restored title",
                "body": "Restored body",
                "rev": "r1",
            }
        ),
    )
    snap.execute(
        "HSET",
        entries_key(scope),
        "purged-1",
        json.dumps(
            {
                "identifier": "purged-1",
                "scope": scope,
                "kind": "lesson",
                "title": "Should stay out",
                "body": "Purged body",
                "rev": "r2",
            }
        ),
    )
    snap.execute(
        "HSET",
        deny_key(scope),
        "snap-deny",
        json.dumps({"reason": "wrong", "rev": ""}),
    )

    res = restore_entries(
        "redis://127.0.0.1:6379/0",
        live_client=live,
        snapshot_client=snap,
    )

    assert res.restored_entries == 1
    assert res.deleted_entries == 1
    assert res.skipped_purged == 1
    assert res.merged_denies == 1
    assert live.execute("HEXISTS", entries_key(scope), "keep-1") == 1
    assert live.execute("HEXISTS", entries_key(scope), "purged-1") == 0
    assert live.execute("HEXISTS", entries_key(scope), "stale-live") == 0
    assert live.execute("HEXISTS", deny_key(scope), "purged-1") == 1
    assert live.execute("HEXISTS", deny_key(scope), "snap-deny") == 1
    assert live.execute("HGET", rev_key(), scope) == "1"
    assert live.get("roadmap:v1:sentinel") == "1"
    assert live.get("roadmap:v1:halt:123") == "halted"
