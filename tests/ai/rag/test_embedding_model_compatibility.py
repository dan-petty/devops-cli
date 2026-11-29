"""A collection records its embedding model, and a different model is refused (#1066)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.models import CodeChunk, SearchResult
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.config.constants import CONST_EXIT_FAILURE
from tests.support.fakes.qdrant import seed_chunk

pytestmark = pytest.mark.usefixtures("keyring_store")

OLD_MODEL = "bge-m3:latest"
NEW_MODEL = "qwen3-embedding:0.6b"


def _store_indexed_with(qdrant: Any, embedder: Any, model: str) -> None:
    """Hold a point of `model` in the code collection, and give the embedder another model."""
    seed_chunk(qdrant, embedder, "def old(): pass", file_path="existing.py", embedding_model=model)
    embedder.model = NEW_MODEL


def test_a_collection_refuses_an_index_run_with_a_different_model_and_keeps_its_points(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    (tmp_path / "main.py").write_text("def hello(): pass\n", encoding="utf-8")
    _store_indexed_with(qdrant, embedder, OLD_MODEL)
    qdrant.calls.clear()
    indexer = WorkspaceIndexer(qdrant=qdrant, embedder=embedder, cache_dir=tmp_path / ".cache")

    with pytest.raises(EmbeddingsError) as exc_info:
        indexer.index_workspace(tmp_path, project="p", include_kb=False)

    err = exc_info.value
    assert (
        err.exit_code,
        err.is_transient,
        OLD_MODEL in str(err),
        NEW_MODEL in str(err),
        "devops ai rag clear --force" in str(err),
    ) == (CONST_EXIT_FAILURE, False, True, True, True)
    assert [
        call[0] for call in qdrant.calls if call[0] in ("delete_collection", "upsert_points")
    ] == []
    assert len(qdrant.collections["devops_code"]) == 1


def test_search_checks_the_model_of_a_collection_once_per_process(
    qdrant: Any, embedder: Any
) -> None:
    _store_indexed_with(qdrant, embedder, OLD_MODEL)
    retriever = SemanticRetriever(
        qdrant=qdrant,
        embedder=embedder,
        code_collection="devops_code",
        docs_collection="devops_docs",
    )

    with pytest.raises(EmbeddingsError) as exc_info:
        retriever.search("test query")
    err = exc_info.value
    assert (err.is_transient, OLD_MODEL in str(err), NEW_MODEL in str(err)) == (False, True, True)

    with pytest.raises(EmbeddingsError) as raised:
        retriever.search("test query again")
    assert raised.value.error_code == "EMBEDDINGS_ERROR"
    assert [call[0] for call in qdrant.calls].count("scroll_points") == 1


def test_two_servers_with_one_label_are_checked_against_their_own_model(
    qdrant: Any, embedder: Any
) -> None:
    """The second server is checked against its own model, not skipped or compared with the first."""
    from tests.support.fakes.qdrant import FakeQdrantClient

    other = FakeQdrantClient()
    other.base_url = "http://example.com:6334"
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=embedder.model)
    seed_chunk(other, embedder, "def a(): pass", embedding_model="other-model")

    SemanticRetriever(qdrant=qdrant, embedder=embedder).search("query")
    with pytest.raises(EmbeddingsError, match="embedding model mismatch"):
        SemanticRetriever(qdrant=other, embedder=embedder).search("query")


def test_hybrid_query_returns_fusion_order_without_weighted_reranking(
    qdrant: Any, embedder: Any
) -> None:
    """With `hybrid=True`, `SemanticRetriever` returns RRF fused order unchanged (#4965)."""

    def make_result(chunk_id: str, vector_score: float, content: str) -> SearchResult:
        chunk = CodeChunk(
            id=chunk_id,
            file_path=f"src/{chunk_id}.py",
            start_line=1,
            end_line=5,
            content=content,
            language="python",
            doc_type="code",
        )
        return SearchResult(chunk=chunk, score=vector_score, vector_score=vector_score)

    first = make_result("high_dense", 0.95, "unrelated helper code")
    second = make_result("exact_symbol", 0.30, "def target_symbol_name(): pass")
    retriever = SemanticRetriever(
        qdrant=qdrant, embedder=embedder, default_top_k=2, default_score_threshold=0.0
    )

    # High cosine score alone vs exact lexical + semantic match: RRF fusion promotes exact_symbol.
    from devops_cli.ai.rag.retriever import hybrid_search_results

    fused = hybrid_search_results("target_symbol_name", [first, second])
    ranked = retriever._rank_results(fused, 2, hybrid=True)

    assert [r.chunk.id for r in ranked] == [r.chunk.id for r in fused]
    assert all(r.rerank_score is None for r in ranked)


def test_no_weighted_reranker_or_constants_in_source() -> None:
    """`SearchReranker` and `DEFAULT_RERANKER_*` / `DEFAULT_RANKER_*` constants are removed (#4965)."""
    from devops_cli.ai.rag import reranker
    from devops_cli.config import defaults

    assert not hasattr(reranker, "SearchReranker")
    assert [
        name for name in vars(defaults) if name.startswith(("DEFAULT_RERANKER_", "DEFAULT_RANKER_"))
    ] == []


def test_retriever_refuses_rerank_and_keeps_hybrid(qdrant: Any, embedder: Any) -> None:
    """`SemanticRetriever` rejects removed `rerank`/`reranker` arguments and keeps `hybrid` (#4965)."""
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, default_score_threshold=0.0)
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=embedder.model)

    reranker_kwargs: dict[str, Any] = {"reranker": object()}
    rerank_kwargs: dict[str, Any] = {"rerank": True}
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'reranker'"):
        SemanticRetriever(qdrant=qdrant, embedder=embedder, **reranker_kwargs)
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'rerank'"):
        retriever.search("a", **rerank_kwargs)
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'rerank'"):
        retriever.retrieve_context("a", **rerank_kwargs)

    results = retriever.search("a", hybrid=True)
    assert len(results) == 1
