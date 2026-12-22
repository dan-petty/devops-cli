"""Tests for `devops roadmap brain purge` (#9701)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

import pytest
from fakeredis import FakeServer

from devops_cli.exceptions.roadmap import BrainStoreError
from devops_cli.roadmap.brain_gate import GateOrigin
from devops_cli.roadmap.brain_purge import purge_entry
from devops_cli.roadmap.brain_store import deny_key, entries_key, pending_key, rev_key
from tests.support.fakes.valkey import valkey_client_on

_NOW = datetime(2026, 12, 22, 4, 0, tzinfo=UTC)


class _PersistenceClient:
    """Wraps a real `ValkeyClient` on `FakeServer` with scripted `INFO persistence` replies."""

    def __init__(self, base: Any, infos: list[dict[str, str]]) -> None:
        self._base = base
        self._infos = list(infos)
        self.commands: list[tuple[Any, ...]] = []

    def scan(self, cursor: int = 0, match: str | None = None) -> tuple[int, list[str]]:
        return self._base.scan(cursor=cursor, match=match)

    def get(self, key: str) -> bytes | None:
        return self._base.get(key)

    def set(self, key: str, value: str) -> bool:
        return self._base.set(key, value)

    def hdel(self, key: str, *fields: str) -> int:
        return self._base.hdel(key, *fields)

    def hscan(self, key: str, cursor: int = 0, count: int = 100) -> tuple[int, dict[str, bytes]]:
        return self._base.hscan(key, cursor=cursor, count=count)

    def execute(self, *args: Any) -> Any:
        self.commands.append(args)
        cmd = str(args[0]).upper()
        if cmd == "INFO" and len(args) > 1 and str(args[1]).lower() == "persistence":
            return (
                self._infos.pop(0)
                if self._infos
                else {
                    "aof_rewrite_scheduled": "0",
                    "aof_rewrite_in_progress": "0",
                    "aof_last_bgrewrite_status": "ok",
                    "rdb_bgsave_in_progress": "0",
                    "rdb_last_bgsave_status": "ok",
                    "rdb_last_save_time": "200",
                }
            )
        if cmd in ("BGREWRITEAOF", "BGSAVE"):
            return "OK"
        return self._base.execute(*args)


def test_purge_removes_entry_pending_copies_rewrites_matching_digest_and_logs_ids_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Purge deletes entry + pending copies, rewrites only matching digest, sets deny & purged_at."""
    base = valkey_client_on(FakeServer(server_type="valkey"))
    secret_text = "UNIQUE_PRIVATE_ENTRY_BODY_TEXT"
    eid = "entry-abc123"
    scope = "acme/repo"
    base.execute(
        "HSET",
        entries_key(scope),
        eid,
        json.dumps({"identifier": eid, "title": "Secret", "body": secret_text}),
    )
    base.execute(
        "HSET",
        pending_key(GateOrigin.CURATOR, scope),
        "pid-copy",
        json.dumps({"identifier": eid, "body": secret_text}),
    )
    match_digest = "roadmap:v1:brain-jobdigest:acme/repo"
    other_digest = "roadmap:v1:brain-jobdigest:acme/other"
    base.set(match_digest, json.dumps({"entries": [eid, "keep-1"]}))
    base.set(other_digest, json.dumps({"entries": ["keep-2"]}))

    client = _PersistenceClient(
        base,
        [
            {"rdb_last_save_time": "100"},
            {
                "aof_rewrite_scheduled": "1",
                "aof_rewrite_in_progress": "0",
                "aof_last_bgrewrite_status": "ok",
            },
            {
                "aof_rewrite_scheduled": "0",
                "aof_rewrite_in_progress": "0",
                "aof_last_bgrewrite_status": "ok",
            },
            {
                "rdb_bgsave_in_progress": "1",
                "rdb_last_bgsave_status": "ok",
                "rdb_last_save_time": "100",
            },
            {
                "rdb_bgsave_in_progress": "0",
                "rdb_last_bgsave_status": "ok",
                "rdb_last_save_time": "101",
            },
        ],
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.brain"):
        res = purge_entry(
            eid,
            reason="privacy",
            client=client,  # type: ignore[arg-type]
            now=_NOW,
            poll_interval=0.0,
            sleep_fn=lambda _s: None,
        )

    assert res.deleted_entries == 1
    assert res.deleted_pending == 1
    assert res.rewritten_digests == 1
    assert base.execute("HEXISTS", entries_key(scope), eid) == 0
    assert base.execute("HEXISTS", pending_key(GateOrigin.CURATOR, scope), "pid-copy") == 0
    assert json.loads(base.get(match_digest)) == {"entries": ["keep-1"]}
    assert json.loads(base.get(other_digest)) == {"entries": ["keep-2"]}
    deny = json.loads(base.execute("HGET", deny_key(scope), eid))
    assert deny["reason"] == "purged"
    assert base.execute("HGET", rev_key(), "purged_at") == _NOW.isoformat()
    # Order: BGREWRITEAOF comes before BGSAVE SCHEDULE.
    cmds = [str(c[0]).upper() for c in client.commands]
    assert cmds.index("BGREWRITEAOF") < cmds.index("BGSAVE")
    # Tombstone log line has id and no entry text.
    logs = "\n".join(r.getMessage() for r in caplog.records)
    assert eid in logs
    assert secret_text not in logs


def test_purge_fails_immediately_when_bgrewriteaof_errors() -> None:
    """`aof_last_bgrewrite_status:err` raises `BrainStoreError` without retrying."""
    base = valkey_client_on(FakeServer(server_type="valkey"))
    client = _PersistenceClient(
        base,
        [
            {"rdb_last_save_time": "50"},
            {
                "aof_rewrite_scheduled": "0",
                "aof_rewrite_in_progress": "0",
                "aof_last_bgrewrite_status": "err",
            },
        ],
    )
    with pytest.raises(BrainStoreError, match="BGREWRITEAOF"):
        purge_entry(
            "entry-err",
            reason="privacy",
            client=client,  # type: ignore[arg-type]
            now=_NOW,
            poll_interval=0.0,
            sleep_fn=lambda _s: None,
        )


def test_purge_dry_run_makes_no_store_call() -> None:
    """`dry_run=True` returns immediately without touching Valkey."""
    res = purge_entry("entry-dry", reason="privacy", dry_run=True)
    assert res.dry_run is True
    assert res.deleted_entries == 0


def test_purge_edge_cases_and_cli_commands() -> None:
    """Cover string INFO parsing, digest formats, BGSAVE error, empty id, and CLI dry-runs."""
    from typer.testing import CliRunner

    from devops_cli.commands.roadmap_brain import brain_app
    from devops_cli.exceptions.validation import ValidationError
    from devops_cli.roadmap.brain_purge import (
        _is_loopback_host,
        _parse_info,
        _strip_entry_from_digest,
    )

    assert _parse_info("# Persistence\naof_rewrite_scheduled:0\nrdb_last_save_time:42\n") == {
        "aof_rewrite_scheduled": "0",
        "rdb_last_save_time": "42",
    }
    assert _strip_entry_from_digest("line-a\neid-1\nline-b", "eid-1") == "line-a\nline-b"
    assert _strip_entry_from_digest(json.dumps(["eid-1", "keep"]), "eid-1") == json.dumps(["keep"])
    assert _strip_entry_from_digest(json.dumps({"other": "eid-1"}), "eid-1") is not None
    assert _is_loopback_host("localhost") is True
    assert _is_loopback_host("") is False

    with pytest.raises(ValidationError, match="non-empty"):
        purge_entry("", reason="privacy")

    base = valkey_client_on(FakeServer(server_type="valkey"))
    base.execute("HSET", pending_key(GateOrigin.CURATOR, "owner"), "eid-direct", "not-json")
    client = _PersistenceClient(
        base,
        [
            {"rdb_last_save_time": "10"},
            {
                "aof_rewrite_scheduled": "0",
                "aof_rewrite_in_progress": "0",
                "aof_last_bgrewrite_status": "ok",
            },
            {
                "rdb_bgsave_in_progress": "0",
                "rdb_last_bgsave_status": "err",
                "rdb_last_save_time": "10",
            },
        ],
    )
    with pytest.raises(BrainStoreError, match="BGSAVE"):
        purge_entry(
            "eid-direct",
            reason="privacy",
            client=client,  # type: ignore[arg-type]
            now=_NOW,
            poll_interval=0.0,
            sleep_fn=lambda _s: None,
        )

    runner = CliRunner()
    r1 = runner.invoke(brain_app, ["purge", "eid-cli", "--reason", "privacy", "--dry-run"])
    r2 = runner.invoke(
        brain_app, ["purge", "eid-cli", "--reason", "privacy", "--dry-run", "--format", "json"]
    )
    r3 = runner.invoke(
        brain_app, ["restore-entries", "--from", "redis://127.0.0.1:6379/0", "--dry-run"]
    )
    r4 = runner.invoke(
        brain_app,
        ["restore-entries", "--from", "redis://127.0.0.1:6379/0", "--dry-run", "--format", "json"],
    )
    assert all(r.exit_code == 0 for r in (r1, r2, r3, r4))
    assert json.loads(r2.stdout)["entry_id"] == "eid-cli"
    assert json.loads(r4.stdout)["dry_run"] is True
