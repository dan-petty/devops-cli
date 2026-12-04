"""Hybrid retrieval: server-side dense + BM25 RRF fusion, and disabling fusion for pure dense."""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.ai.rag.retriever import SemanticRetriever
from tests.support.fakes.qdrant import seed_scored_chunk

pytestmark = pytest.mark.usefixtures("keyring_store")


def _retriever_with(qdrant: Any, embedder: Any) -> SemanticRetriever:
    """A retriever over a store that holds a thematic chunk and a chunk that defines the symbol."""
    vector = embedder.embed_query("_set_cached")
    seed_scored_chunk(
        qdrant,
        vector,
        0.95,
        "general discussion of caching strategy",
        point_id="semantic",
        file_path="src/semantic.py",
    )
    seed_scored_chunk(
        qdrant,
        vector,
        0.30,
        "def _set_cached(key, value): ...",
        point_id="exact",
        file_path="src/exact.py",
    )
    return SemanticRetriever(
        qdrant=qdrant, embedder=embedder, default_top_k=5, default_score_threshold=0.0
    )


def test_hybrid_of_empty_store_is_empty(qdrant: Any, embedder: Any) -> None:
    """Searching an empty store returns an empty list."""
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder)
    assert retriever.search("_set_cached") == []


def test_search_records_fused_score_when_hybrid_enabled(qdrant: Any, embedder: Any) -> None:
    """Hybrid search forwards query_text and populates fused_score from RRF."""
    results = _retriever_with(qdrant, embedder).search("_set_cached")

    assert results[0].fused_score == results[0].score
    search_call = next(c for c in qdrant.calls if c[0] == "search_points")
    assert search_call[2]["query_text"] == "_set_cached"
    assert search_call[2]["rrf_k"] == 61
    assert search_call[2]["prefetch_limit"] == 100


def test_search_applies_hybrid_fusion_by_default(qdrant: Any, embedder: Any) -> None:
    """Search fuses lexical ranking into the dense results unless told otherwise."""
    results = _retriever_with(qdrant, embedder).search("_set_cached")

    assert results[0].chunk.id == "exact"


def test_search_can_disable_hybrid_fusion(qdrant: Any, embedder: Any) -> None:
    """Purely semantic retrieval remains available."""
    results = _retriever_with(qdrant, embedder).search("_set_cached", hybrid=False)

    assert results[0].chunk.id == "semantic"
