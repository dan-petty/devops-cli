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
    assert search_call[2]["limit"] == 7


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


class _TiedOrderFlippingQdrant:
    """Thin wrapper over `FakeQdrantClient` that gives fused hits one equal score and flips order
    on every second call to model Qdrant's non-deterministic RRF tie ordering (#9662)."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self._fused_calls = 0

    @property
    def calls(self) -> list[Any]:
        return list(self._inner.calls)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def search_points(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        hits: list[dict[str, Any]] = self._inner.search_points(*args, **kwargs)
        if kwargs.get("query_text") is not None:
            self._fused_calls += 1
            tied = [{**hit, "score": 0.5} for hit in hits]
            if self._fused_calls % 2 == 0:
                tied.reverse()
            return tied
        return hits


def _seed_tied_store(qdrant: Any, embedder: Any, count: int) -> SemanticRetriever:
    vector = embedder.embed_query("tie_query")
    for idx in range(count):
        seed_scored_chunk(
            qdrant,
            vector,
            0.8,
            f"tie_query chunk {idx}",
            point_id=f"pt-{count - idx:02d}",
            file_path=f"src/mod_{idx % 4:02d}.py",
            start_line=(count - idx) * 10,
        )
    return SemanticRetriever(
        qdrant=_TiedOrderFlippingQdrant(qdrant),
        embedder=embedder,
        collection="devops_rag",
        default_top_k=10,
    )


def test_tied_rrf_hits_keep_one_order_across_repeat_calls(qdrant: Any, embedder: Any) -> None:
    """Two identical fused calls with `top_k=10` return the same point ids in the same order."""
    retriever = _seed_tied_store(qdrant, embedder, 10)
    first = [r.chunk.id for r in retriever.search("tie_query", top_k=10)]
    second = [r.chunk.id for r in retriever.search("tie_query", top_k=10)]
    assert len(first) == 10
    assert first == second


def test_tied_rrf_hits_use_deterministic_tie_break_key(qdrant: Any, embedder: Any) -> None:
    """Equal-score fused hits order by `(file_path, start_line, id)`."""
    vector = embedder.embed_query("tie_query")
    specs = [
        ("id-b", "src/b.py", 10),
        ("id-a2", "src/a.py", 20),
        ("id-a1-z", "src/a.py", 10),
        ("id-a1-a", "src/a.py", 10),
    ]
    for point_id, file_path, start_line in specs:
        seed_scored_chunk(
            qdrant,
            vector,
            0.8,
            f"tie_query {point_id}",
            point_id=point_id,
            file_path=file_path,
            start_line=start_line,
        )
    retriever = SemanticRetriever(
        qdrant=_TiedOrderFlippingQdrant(qdrant), embedder=embedder, collection="devops_rag"
    )
    results = retriever.search("tie_query", top_k=10)
    assert [r.chunk.id for r in results] == ["id-a1-a", "id-a1-z", "id-a2", "id-b"]


def test_hybrid_search_over_fetches_the_tie_margin_and_dense_does_not(
    qdrant: Any, embedder: Any
) -> None:
    """Hybrid search requests `k + 2` hits (including at `top_k=100`); dense-only requests `k`."""
    qdrant.ensure_collection("devops_rag", 4)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    retriever.search("tie_query", top_k=100)
    retriever.search("tie_query", top_k=10)
    retriever.search("tie_query", top_k=10, hybrid=False)
    limits = [call[2]["limit"] for call in qdrant.calls if call[0] == "search_points"]
    assert limits == [102, 12, 10]


def test_tied_rrf_hits_return_same_set_with_tie_at_the_cut(qdrant: Any, embedder: Any) -> None:
    """Twelve equal-score hits returned in opposite orders yield the same top-10 ids."""
    retriever = _seed_tied_store(qdrant, embedder, 12)
    first = [r.chunk.id for r in retriever.search("tie_query", top_k=10)]
    second = [r.chunk.id for r in retriever.search("tie_query", top_k=10)]
    assert len(first) == 10
    assert first == second
