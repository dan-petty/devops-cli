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
        self.batches: list[list[Any]] = []

    def scan(self, cursor: int = 0, match: str | None = None) -> tuple[int, list[str]]:
        return self._base.scan(cursor=cursor, match=match)

    def get(self, key: str) -> bytes | None:
        return self._base.get(key)

    def pipeline(self, commands: Any) -> list[Any]:
        self.batches.append(list(commands))
        return self._base.pipeline(commands)  # type: ignore[no-any-return]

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


def _purge_from(base: Any, entry_id: str) -> int:
    """Purge `entry_id` with each save done at once, and give the count of rewritten digests."""
    saves = [{"rdb_last_save_time": "100"}, {}, {"rdb_last_save_time": "101"}]
    result = purge_entry(
        entry_id,
        reason="privacy",
        client=_PersistenceClient(base, saves),  # type: ignore[arg-type]
        now=_NOW,
        poll_interval=0.0,
        sleep_fn=lambda _s: None,
    )
    return result.rewritten_digests


def test_purge_keeps_the_end_of_a_job_digest() -> None:
    """A digest expires 3 days after its last write (#11724). The rewrite of a purge is no such
    write, and it never makes the key permanent."""
    base = valkey_client_on(FakeServer(server_type="valkey"))
    key = "roadmap:v1:brain-jobdigest:acme/repo"
    entries = [{"identifier": name, "body": f"Text of {name}."} for name in ("gone", "kept")]
    base.set(key, json.dumps({"schema": 1, "entries": entries}), ex=500)

    assert _purge_from(base, "gone") == 1

    assert json.loads(base.get(key))["entries"] == [entries[1]]
    assert 0 < base.execute("TTL", key) <= 500


def test_purge_writes_no_digest_that_ended_during_the_run() -> None:
    """The key can expire between the read and the write. A write would keep it for ever."""

    class _Ending:
        def __init__(self, client: Any) -> None:
            self._client = client

        def __getattr__(self, name: str) -> Any:
            return getattr(self._client, name)

        def get(self, key: str) -> Any:
            raw = self._client.get(key)
            self._client.delete(key)
            return raw

    base = valkey_client_on(FakeServer(server_type="valkey"))
    key = "roadmap:v1:brain-jobdigest:acme/repo"
    base.set(key, json.dumps({"schema": 1, "entries": ["gone"]}), ex=500)

    assert _purge_from(_Ending(base), "gone") == 0

    assert base.execute("EXISTS", key) == 0


@pytest.mark.parametrize(
    "damaged",
    [
        pytest.param("[]", id="list"),
        pytest.param("7", id="number"),
        pytest.param('"x"', id="text"),
        pytest.param("null", id="null"),
        pytest.param("7" * 5_000, id="too-many-digits"),
        pytest.param("[" * 200_000 + "]" * 200_000, id="too-deep"),
    ],
)
def test_a_pending_value_that_is_no_record_stops_no_purge(damaged: str) -> None:
    """The purge deletes the entry first, so an error in the pending hashes would leave the copies,
    the digest, the deny and the files on disk as they were (#11904)."""
    base = valkey_client_on(FakeServer(server_type="valkey"))
    eid, scope, digest = "entry-abc123", "acme/repo", "roadmap:v1:brain-jobdigest:acme/repo"
    pending = pending_key(GateOrigin.WORKSTATION, scope)
    base.execute("HSET", entries_key(scope), eid, json.dumps({"identifier": eid}))
    copy = json.dumps({"identifier": eid})
    base.execute("HSET", pending, "damaged", damaged, "copy", copy, "other", "7")
    base.set(digest, json.dumps({"entries": [eid, "keep-1"]}))
    client = _PersistenceClient(base, [{"rdb_last_save_time": "100"}])

    result = purge_entry(eid, reason="privacy", client=client, now=_NOW)  # type: ignore[arg-type]

    assert (result.deleted_entries, result.deleted_pending, result.rewritten_digests) == (1, 1, 1)
    assert base.execute("HKEYS", pending) == ["damaged", "other"]
    assert json.loads(base.get(digest)) == {"entries": ["keep-1"]}
    assert json.loads(base.execute("HGET", deny_key(scope), eid))["reason"] == "purged"
    assert base.execute("HGET", rev_key(), "purged_at") == _NOW.isoformat()
    assert {"BGREWRITEAOF", "BGSAVE"} <= {str(command[0]) for command in client.commands}

    # The id of the damaged proposal deletes it: a field goes by its name.
    client = _PersistenceClient(base, [{"rdb_last_save_time": "100"}])
    result = purge_entry("damaged", reason="damaged", client=client, now=_NOW)  # type: ignore[arg-type]
    assert (result.deleted_pending, base.execute("HKEYS", pending)) == (1, ["other"])


def test_a_key_of_another_type_stops_no_purge(caplog: pytest.LogCaptureFixture) -> None:
    """The store user of the endpoint can write a text or a list under a key of the pending prefix.
    `HGETALL` of it fails, and the purge deleted the entry before (#11930)."""
    base = valkey_client_on(FakeServer(server_type="valkey"))
    eid, scope, digests = "entry-abc123", "acme/repo", "roadmap:v1:brain-jobdigest"
    pending = pending_key(GateOrigin.WORKSTATION, scope)
    text, listed = pending_key(GateOrigin.WORKSTATION, "owner"), f"{pending}-Private text"
    base.set(text, "Private text")
    base.execute("RPUSH", listed, "Private text")
    base.execute("SADD", f"{digests}:acme/other", eid)
    base.execute("HSET", entries_key(scope), eid, json.dumps({"identifier": eid}))
    base.execute("HSET", pending, "copy", json.dumps({"identifier": eid}))
    base.set(f"{digests}:{scope}", json.dumps({"entries": [eid, "keep-1"]}))
    client = _PersistenceClient(base, [{"rdb_last_save_time": "100"}])

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.brain"):
        result = purge_entry(eid, reason="privacy", client=client, now=_NOW)  # type: ignore[arg-type]

    assert (result.deleted_entries, result.deleted_pending, result.rewritten_digests) == (1, 1, 1)
    assert base.execute("EXISTS", pending, text, listed) == 2
    assert json.loads(base.get(f"{digests}:{scope}")) == {"entries": ["keep-1"]}
    assert json.loads(base.execute("HGET", deny_key(scope), eid))["reason"] == "purged"
    assert base.execute("HGET", rev_key(), "purged_at") == _NOW.isoformat()
    lines = [json.loads(item.message) for item in caplog.records if item.message.startswith("{")]
    left_out = {"event": "brain_purge_left_out"}
    assert lines == [
        left_out | {"prefix": "roadmap:v1:brain-pending-", "key": text, "type": "string"},
        left_out | {"prefix": "roadmap:v1:brain-pending-", "key": "", "type": "list"},
        left_out | {"prefix": "roadmap:v1:brain-jobdigest:", "key": "", "type": "set"},
    ]
    assert "Private text" not in caplog.text
    # One round trip reads the types of all keys of a prefix.
    assert [len(batch) for batch in client.batches] == [1, 3, 2]


def test_a_key_that_ends_after_the_scan_gets_no_log_line(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A digest key with a time to live can end between the scan and the read of the types."""
    base = valkey_client_on(FakeServer(server_type="valkey"))
    client = _PersistenceClient(base, [{"rdb_last_save_time": "100"}])
    gone = "roadmap:v1:brain-jobdigest:acme/repo"

    def scan(cursor: int, match: str) -> tuple[int, list[str]]:
        return 0, [gone] if gone.startswith(match.removesuffix("*")) else []

    monkeypatch.setattr(client, "scan", scan)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.brain"):
        purge_entry("entry-abc123", reason="privacy", client=client, now=_NOW)  # type: ignore[arg-type]

    assert client.batches[-1] == [("TYPE", gone)]
    assert "brain_purge_left_out" not in caplog.text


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
