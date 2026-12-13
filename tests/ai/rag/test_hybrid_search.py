"""Hybrid retrieval: server-side dense + BM25 RRF fusion, and disabling fusion for pure dense."""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.ai.rag.models import SearchResult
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
        qdrant=qdrant, embedder=embedder, collection="devops_rag", default_top_k=5
    )


def test_hybrid_of_empty_store_is_empty(qdrant: Any, embedder: Any) -> None:
    """Searching a collection with no point returns an empty list."""
    qdrant.ensure_collection("devops_rag", 4)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    assert retriever.search("_set_cached") == []


def test_a_hybrid_search_forwards_the_query_text_and_the_fusion_settings(
    qdrant: Any, embedder: Any
) -> None:
    """Hybrid search sends `query_text` for the server-side BM25 prefetch and the RRF settings."""
    results = _retriever_with(qdrant, embedder).search("_set_cached")

    assert {round(result.score, 6) for result in results} != {0.0}
    search_call = next(c for c in qdrant.calls if c[0] == "search_points")
    assert search_call[2]["query_text"] == "_set_cached"
    assert search_call[2]["rrf_k"] == 61
    assert search_call[2]["prefetch_limit"] == 100
    assert search_call[2]["limit"] == 5


def test_a_result_holds_its_chunk_and_its_score_only() -> None:
    assert set(SearchResult.model_fields) == {"chunk", "score"}


def test_search_applies_hybrid_fusion_by_default(qdrant: Any, embedder: Any) -> None:
    """Search fuses lexical ranking into the dense results unless told otherwise."""
    results = _retriever_with(qdrant, embedder).search("_set_cached")

    assert results[0].chunk.id == "exact"


def test_search_can_disable_hybrid_fusion(qdrant: Any, embedder: Any) -> None:
    """Purely semantic retrieval remains available."""
    results = _retriever_with(qdrant, embedder).search("_set_cached", hybrid=False)

    assert results[0].chunk.id == "semantic"
