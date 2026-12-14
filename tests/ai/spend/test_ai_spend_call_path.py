"""Tests for the bounded `call_path` label on AI requests and spend ledger rows (#9133)."""

from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path
from typing import Any

import httpx2
import pytest

from devops_cli.ai.client.unified import LLMClient
from devops_cli.ai.spend.ledger import SpendLedger, track_request_spend
from devops_cli.ai.spend.models import SpendRecord
from devops_cli.config.constants import CONST_SPEND_REQUEST_TYPE_EMBEDDING
from devops_cli.config.settings import AIConfig
from devops_cli.telemetry.instruments import (
    AI_CALL_PATH_CHAT,
    AI_CALL_PATH_EMBEDDINGS,
    AI_CALL_PATH_PYDANTIC_AI,
    AI_CALL_PATH_STREAM,
    AI_CALL_PATHS,
    INSTRUMENTS,
    validate_ai_call_path,
)

_LEGACY_SCHEMA_NO_CALL_PATH = """
CREATE TABLE ai_spend_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    provider TEXT NOT NULL,
    server TEXT NOT NULL,
    backend_info TEXT,
    backend TEXT NOT NULL DEFAULT '',
    served_by TEXT,
    model TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    cached INTEGER NOT NULL DEFAULT 0,
    request_type TEXT NOT NULL DEFAULT 'chat',
    duration_seconds REAL NOT NULL DEFAULT 0.0,
    stage TEXT,
    finish_reason TEXT,
    pricing_source TEXT,
    reasoning_tokens INTEGER NOT NULL DEFAULT 0,
    served_model TEXT,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0
);
"""


def test_call_path_counter_and_ledger_record_each_client_path(tmp_path: Path, otlp: Any) -> None:
    """Chat, stream, and pydantic-ai calls emit exact bounded `call_path` labels and rows."""
    ledger = SpendLedger(db_path=tmp_path / "spend.db")

    for path in (AI_CALL_PATH_CHAT, AI_CALL_PATH_STREAM, AI_CALL_PATH_PYDANTIC_AI):
        rec = track_request_spend(
            provider="gateway",
            model="local/qwen3.8:27b",
            server="llm.example.com",
            prompt_tokens=10,
            completion_tokens=5,
            call_path=path,
            ledger=ledger,
        )
        assert rec is not None
        assert rec.call_path == path

    samples = otlp.points("devops_cli_ai_requests_total")
    sample_paths = {attrs["call_path"] for attrs, _value in samples}
    assert sample_paths == {"llm_client_chat", "llm_client_stream", "pydantic_ai"}
    assert len(samples) == 3

    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        rows = [
            row[0] for row in conn.execute("SELECT call_path FROM ai_spend_records ORDER BY id")
        ]
    assert rows == ["llm_client_chat", "llm_client_stream", "pydantic_ai"]


def test_spend_ledger_record_request_persists_stream_and_chat_paths(tmp_path: Path) -> None:
    """Direct `SpendLedger.record_request` persists `call_path` for stream and chat calls."""
    ledger = SpendLedger(db_path=tmp_path / "spend.db")

    stream_rec = ledger.record_request(
        provider="gateway",
        server="llm.example.com",
        model="local/qwen3.8:27b",
        prompt_tokens=10,
        completion_tokens=5,
        cost_usd=0.0,
        request_type="stream",
        call_path=AI_CALL_PATH_STREAM,
    )
    chat_rec = ledger.record_request(
        provider="gateway",
        server="llm.example.com",
        model="local/qwen3.8:27b",
        prompt_tokens=10,
        completion_tokens=5,
        cost_usd=0.0,
        request_type="chat_dispatch",
        call_path=AI_CALL_PATH_CHAT,
    )
    emb_rec = ledger.record_request(
        provider="gateway",
        server="llm.example.com",
        model="bge-m3",
        prompt_tokens=10,
        completion_tokens=0,
        cost_usd=0.0,
        request_type=CONST_SPEND_REQUEST_TYPE_EMBEDDING,
    )

    assert stream_rec is not None
    assert stream_rec.call_path == "llm_client_stream"
    assert chat_rec is not None
    assert chat_rec.call_path == "llm_client_chat"
    assert emb_rec is not None
    assert emb_rec.call_path == AI_CALL_PATH_EMBEDDINGS

    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        rows = [
            row[0] for row in conn.execute("SELECT call_path FROM ai_spend_records ORDER BY id")
        ]
    assert rows == ["llm_client_stream", "llm_client_chat", "embeddings"]


@pytest.mark.parametrize("bad_path", ["unknown_path", "", "LLM_CLIENT_CHAT"])
def test_unknown_call_path_rejected_before_metric_or_ledger_write(
    tmp_path: Path, otlp: Any, bad_path: str
) -> None:
    """An unlisted `call_path` raises `ValueError` and writes no metric sample or ledger row."""
    ledger = SpendLedger(db_path=tmp_path / "spend.db")

    with pytest.raises(ValueError, match="call_path"):
        track_request_spend(
            provider="gateway",
            model="local/qwen3.8:27b",
            server="llm.example.com",
            prompt_tokens=10,
            completion_tokens=5,
            call_path=bad_path,
            ledger=ledger,
        )

    with pytest.raises(ValueError, match="call_path"):
        ledger.record_request(
            provider="gateway",
            server="llm.example.com",
            model="local/qwen3.8:27b",
            prompt_tokens=10,
            completion_tokens=5,
            cost_usd=0.0,
            call_path=bad_path,
        )

    assert otlp.points("devops_cli_ai_requests_total") == []
    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM ai_spend_records").fetchone()[0]
    assert count == 0


def test_legacy_ledger_migrates_and_keeps_existing_rows_with_empty_call_path(
    tmp_path: Path,
) -> None:
    """Opening a pre-existing ledger adds `call_path` with empty default and preserves rows."""
    db_path = tmp_path / "legacy_spend.db"
    with contextlib.closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(_LEGACY_SCHEMA_NO_CALL_PATH)
        conn.execute(
            """
            INSERT INTO ai_spend_records (
                timestamp, provider, server, model, prompt_tokens, completion_tokens, total_tokens
            ) VALUES ('2026-12-01T00:00:00+00:00', 'gateway', 'llm.example.com', 'qwen', 10, 5, 15)
            """
        )

    ledger = SpendLedger(db_path=db_path)
    new_rec = ledger.record_request(
        provider="gateway",
        server="llm.example.com",
        model="qwen",
        prompt_tokens=20,
        completion_tokens=10,
        cost_usd=0.0,
        call_path=AI_CALL_PATH_PYDANTIC_AI,
    )
    assert new_rec is not None
    assert new_rec.call_path == "pydantic_ai"

    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        rows = [
            row[0] for row in conn.execute("SELECT call_path FROM ai_spend_records ORDER BY id")
        ]
    assert rows == ["", "pydantic_ai"]

    legacy_model = SpendRecord(
        timestamp="2026-12-01T00:00:00+00:00",
        provider="gateway",
        server="llm.example.com",
        model="qwen",
    )
    assert legacy_model.call_path == ""


def test_instrument_metadata_and_closed_set() -> None:
    """`devops_cli_ai_requests_total` metadata names `call_path` and validates the closed set."""
    declared = {instrument.name: instrument for instrument in INSTRUMENTS}
    assert "call_path" in declared["devops_cli_ai_requests_total"].description
    for path in AI_CALL_PATHS:
        assert validate_ai_call_path(path) == path


def test_llm_client_chat_stream_and_pydantic_ai_record_distinct_call_paths(
    tmp_path: Path, otlp: Any, monkeypatch: pytest.MonkeyPatch, web: Any
) -> None:
    """Real `LLMClient.chat`, `LLMClient.stream`, and `build_agent` record their call paths."""
    from pydantic_ai.models.test import TestModel

    from devops_cli.ai.client.factory import build_agent
    from tests.support.llm_stream_fakes import SSE, completion_chunks

    ledger = SpendLedger(db_path=tmp_path / "spend.db")
    monkeypatch.setattr("devops_cli.ai.spend.ledger.get_spend_ledger", lambda db_path=None: ledger)

    def _sse_body(text: str) -> bytes:
        return b"".join(
            completion_chunks(
                {
                    "id": "chat-1",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "qwen-test",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": text},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
                }
            )
        )

    web.serve(
        lambda _req: httpx2.Response(200, headers={"content-type": SSE}, content=_sse_body("ok"))
    )

    monkeypatch.setenv("DEVOPS_CLI_AI_API_KEY", "test-key")
    cfg = AIConfig(
        provider="gateway",
        model="qwen-test",
        gateway_url="http://llm.example.com",
    )
    client = LLMClient(cfg)
    assert client.chat("sys", "hello", use_cache=False) == "ok"
    assert "".join(client.chat_stream("sys", "hello")) == "ok"

    agent = build_agent(TestModel(custom_output_text="agent-ok"), name="call_path_test")
    assert agent.run_sync("ping").output == "agent-ok"

    points = otlp.points("devops_cli_ai_requests_total")
    assert [attrs["call_path"] for attrs, _val in points] == [
        "llm_client_chat",
        "llm_client_stream",
        "pydantic_ai",
    ]
    with contextlib.closing(sqlite3.connect(ledger.db_path)) as conn:
        rows = [
            row[0] for row in conn.execute("SELECT call_path FROM ai_spend_records ORDER BY id")
        ]
    assert rows == ["llm_client_chat", "llm_client_stream", "pydantic_ai"]
