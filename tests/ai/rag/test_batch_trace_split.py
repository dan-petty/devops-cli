"""The spans of one index run sit in traces of at most 200 batches (#11815)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient as NativeQdrantClient

from devops_cli.ai.rag.embeddings import EmbeddingsEngine
from devops_cli.ai.rag.indexer import WorkspaceIndexer, _BatchRun, _file_key
from devops_cli.ai.rag.models import CodeChunk
from devops_cli.ai.rag.qdrant import QdrantClient
from devops_cli.config.settings import AIConfig
from devops_cli.telemetry import trace_span
from tests.support.embedding_replies import gateway_engine, gateway_reply, serve
from tests.support.fakes.http import WebFake
from tests.support.fakes.otlp import ExportedSpan, FakeCollector
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = pytest.mark.usefixtures("keyring_store")


class FixedVectorEngine(EmbeddingsEngine):
    """An engine whose model answers every text with the same unit vector."""

    def __init__(self, *, batch_size: int = 1) -> None:
        super().__init__(AIConfig(provider="custom", ollama_urls=[]), valkey_client=None)
        self.batch_size = batch_size
        self.model = "test-model"

    @property
    def dimension(self) -> int:
        return 4

    def _dispatch_embed(self, prefixed_miss: list[str]) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in prefixed_miss]


def _chunks(count: int) -> list[CodeChunk]:
    return [
        CodeChunk(
            id=str(uuid4()),
            file_path=f"file_{n}.py",
            start_line=1,
            end_line=2,
            content=f"text of chunk {n}",
            project_name="example/app",
            visibility="public",
        )
        for n in range(count)
    ]


def _index_in_span(tmp_path: Path, chunks: list[CodeChunk], embedder: Any, qdrant: Any) -> None:
    """Run one `_upsert_chunks` inside an `ai.rag.index_workspace` span."""
    indexer = WorkspaceIndexer(
        qdrant=qdrant,
        embedder=embedder,
        collection="devops_rag",
        cache_dir=tmp_path,
    )
    counts = Counter(_file_key(chunk) for chunk in chunks)
    with trace_span("ai.rag.index_workspace", attributes={"rag.root_dir": "."}):
        indexer._upsert_chunks(
            chunks,
            {},
            {},
            pending=Counter(counts),
            chunk_counts=counts,
            new_ids={},
            run=_BatchRun(),
        )


def _upsert(
    otlp: FakeCollector, tmp_path: Path, chunks: list[CodeChunk], embedder: Any, qdrant: Any
) -> tuple[ExportedSpan, list[ExportedSpan]]:
    """Return the `ai.rag.index_workspace` span of one index run, and all exported spans."""
    _index_in_span(tmp_path, chunks, embedder, qdrant)
    spans = otlp.spans
    (workspace_span,) = [span for span in spans if span.name == "ai.rag.index_workspace"]
    return workspace_span, spans


def _named(spans: list[ExportedSpan], name: str) -> list[ExportedSpan]:
    return [span for span in spans if span.name == name]


def test_201_batches_are_split_into_two_linked_traces(tmp_path: Path, otlp: FakeCollector) -> None:
    chunks = _chunks(201)
    workspace_span, spans = _upsert(
        otlp, tmp_path, chunks, FixedVectorEngine(), cast(Any, FakeQdrantClient())
    )

    groups = _named(spans, "ai.rag.upsert_chunk_batch_group")
    batches = _named(spans, "ai.rag.upsert_chunk_batch")
    by_trace = Counter(span.trace_id for span in batches)

    assert len(groups) == 2
    assert len({group.trace_id for group in groups}) == 2
    assert max(by_trace.values()) <= 200
    assert sum(by_trace.values()) == 201

    second = next(group for group in groups if group.attributes["rag.group_index"] == "1")
    assert second.parent_span_id is None
    assert second.links == ((workspace_span.trace_id, workspace_span.span_id),)
    assert any(
        span.attributes["rag.batch_index"] == "200" and span.trace_id == second.trace_id
        for span in batches
    )


def test_200_batches_are_one_linked_trace(tmp_path: Path, otlp: FakeCollector) -> None:
    workspace_span, spans = _upsert(
        otlp, tmp_path, _chunks(200), FixedVectorEngine(), cast(Any, FakeQdrantClient())
    )

    (group,) = _named(spans, "ai.rag.upsert_chunk_batch_group")
    batches = _named(spans, "ai.rag.upsert_chunk_batch")

    assert group.parent_span_id is None
    assert group.links == ((workspace_span.trace_id, workspace_span.span_id),)
    assert len(batches) == 200
    assert {batch.trace_id for batch in batches} == {group.trace_id}
    assert group.trace_id != workspace_span.trace_id


def test_the_repositories_of_one_pass_do_not_share_a_trace_of_batches(
    tmp_path: Path, otlp: FakeCollector
) -> None:
    """One command span holds each repository of a pass, so no batch can stay in its trace."""
    with trace_span("cli.rag"):
        for _ in range(3):
            _index_in_span(
                tmp_path, _chunks(150), FixedVectorEngine(), cast(Any, FakeQdrantClient())
            )

    by_trace = Counter(span.trace_id for span in _named(otlp.spans, "ai.rag.upsert_chunk_batch"))

    assert sorted(by_trace.values()) == [150, 150, 150]


@pytest.mark.filterwarnings("ignore:Payload indexes have no effect in the local Qdrant")
def test_two_batches_keep_the_spans_and_attributes_of_a_batch(
    tmp_path: Path, otlp: FakeCollector, web: WebFake
) -> None:
    serve(web, gateway_reply)
    qdrant = QdrantClient(
        "http://example.com:6333",
        client=NativeQdrantClient(location=":memory:"),
        allow_private_network=True,
        timeout=5.0,
    )
    qdrant.ensure_collection("devops_rag", 4)
    chunks = _chunks(256)
    _workspace_span, spans = _upsert(otlp, tmp_path, chunks, gateway_engine(), qdrant)

    (group,) = _named(spans, "ai.rag.upsert_chunk_batch_group")
    in_group = [span for span in spans if span.trace_id == group.trace_id]
    batches = sorted(
        _named(in_group, "ai.rag.upsert_chunk_batch"),
        key=lambda span: span.attributes["rag.batch_index"],
    )

    assert [batch.attributes["rag.batch_index"] for batch in batches] == ["0", "1"]
    for batch in batches:
        assert batch.attributes["rag.collection_name"] == "devops_rag"
        assert batch.attributes["rag.batch_chunks_count"] == "128"
        assert batch.attributes["rag.total_chunks"] == "256"

    embeds = _named(in_group, "ai.rag.embed_texts")
    upserts = _named(in_group, "qdrant.upsert_points")
    assert len(embeds) == 2
    assert len(upserts) == 2
    for span in embeds:
        assert {
            "rag.texts_count": "128",
            "rag.model": "bge-m3:latest",
            "rag.provider": "gateway",
            "rag.is_query": False,
        }.items() <= span.attributes.items()
    for span in upserts:
        assert {
            "db.system",
            "db.operation",
            "db.collection.name",
            "collection",
            "points_count",
        } <= set(span.attributes)
    assert all(upsert.attributes["points_count"] == "128" for upsert in upserts)
