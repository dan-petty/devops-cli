"""Tests for the small helpers of the brain upkeep and the entry reader (#9640)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.exceptions.valkey import ValkeyConnectionError
from devops_cli.exceptions.valkey import ValkeyError as StoreValkeyError
from devops_cli.roadmap import brain_store, brain_upkeep
from devops_cli.roadmap.brain_gate import GateOrigin

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


class _Client:
    def __init__(self, raw: Any = None, error: Exception | None = None) -> None:
        self.raw = raw
        self.error = error
        self.piped: list[Any] = []

    def execute(self, *args: Any) -> Any:
        if self.error:
            raise self.error
        return self.raw

    def pipeline(self, commands: Any) -> None:
        if self.error:
            raise self.error
        self.piped.append(commands)


def test_cosine_of_unequal_and_zero_vectors_is_zero() -> None:
    assert brain_upkeep._cosine([1.0], [1.0, 2.0]) == 0.0
    assert brain_upkeep._cosine([0.0, 0.0], [1.0, 2.0]) == 0.0
    assert brain_upkeep._cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)


def test_log_entry_pairs_logs_each_pair(caplog: pytest.LogCaptureFixture) -> None:
    pair = brain_upkeep.EntryPair(a="x", b="y", similarity=0.9)
    with caplog.at_level(logging.INFO):
        brain_upkeep._log_entry_pairs([pair])
    assert "brain_review_pair" in caplog.text


def test_entries_of_reads_a_flat_reply_and_skips_canary_and_bad_values() -> None:
    client = _Client([b"a", b'{"state": "active"}', b"_canary", b"{}", b"b", b"nope"])
    assert brain_store.entries_of("Org/Repo", client=client) == {"a": {"state": "active"}}


def test_entries_of_raises_when_the_store_fails() -> None:
    with pytest.raises(brain_store.BrainStoreError, match="failed"):
        brain_store.entries_of("org/repo", client=_Client(error=StoreValkeyError("x")))


def test_active_entries_skips_inactive_future_schema_and_canary() -> None:
    future = brain_store.SCHEMA + 1
    client = _Client(
        {
            "ok": '{"state": "active"}',
            "gone": '{"state": "superseded"}',
            "new": f'{{"schema": {future}}}',
        }
    )
    assert set(brain_upkeep._active_entries("org/repo", client)) == {"ok"}


def test_score_record_uses_timestamps_and_links() -> None:
    fresh = brain_upkeep._score_record({"updated_at": NOW.isoformat(), "links": ["a", "b"]}, NOW)
    bad = brain_upkeep._score_record({"created_at": "not a date"}, NOW)
    assert fresh > bad


def test_write_planned_pipes_one_command_per_change_and_wraps_errors() -> None:
    proposal = SimpleNamespace(
        record={}, rev="r1", id="p1", origin=GateOrigin.JOB, scope="org/repo", sources=[]
    )
    item = SimpleNamespace(
        proposal=proposal, support=1, fields=lambda moment: {"planned_rev": "r1"}
    )
    client = _Client()
    planned: Any = [item]
    brain_upkeep._write_planned(client, planned, NOW)
    assert len(client.piped[0]) == 1
    with pytest.raises(brain_store.BrainStoreError, match="failed"):
        brain_upkeep._write_planned(_Client(error=ValkeyConnectionError("x")), planned, NOW)


def test_run_proposals_off_writes_nothing() -> None:
    out = brain_upkeep.run_proposals("org/repo", mode="off", now=NOW)
    assert (out.task, out.result) == ("proposals", "off")


def test_run_daily_tempfails_when_the_tier_is_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(_tier: Any) -> None:
        raise ValkeyConnectionError("down")

    monkeypatch.setattr(brain_upkeep, "assert_tier_reachable", refuse)
    out = brain_upkeep.run_daily("org/repo", mode="plan", tier=object(), now=NOW)
    assert (out.result, out.exit_code) == ("tempfail", CONST_EXIT_TEMPFAIL)


def test_scan_keys_that_gives_no_step_raises_the_project_error() -> None:
    """A scan that gives no step raises the project `ValkeyError`, which the handlers catch."""
    from devops_cli.exceptions.valkey import ValkeyError
    from devops_cli.roadmap import brain_audit

    class _SilentTier:
        def scan(self, *_a: Any) -> None:
            return None

    with pytest.raises(ValkeyError, match="scan failed while reading brain keys"):
        brain_audit.scan_keys(_SilentTier(), "roadmap:v1:brain-*:*")
