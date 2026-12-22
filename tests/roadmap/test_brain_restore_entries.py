"""Tests for `devops roadmap brain restore-entries` (#9701)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions.validation import ValidationError
from devops_cli.roadmap.brain_purge import restore_entries, validate_loopback_url
from devops_cli.roadmap.brain_store import deny_key, entries_key, rev_key
from tests.support.fakes.valkey import valkey_client_on

_NOW = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)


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
        now=_NOW,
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
