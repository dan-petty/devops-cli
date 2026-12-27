"""A collection records its embedding model, and a different model is refused (#1066)."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.indexer import WorkspaceIndexer
from devops_cli.ai.rag.qdrant import QdrantCollectionNotFoundError
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.config.constants import CONST_EXIT_FAILURE
from tests.support.fakes.qdrant import seed_chunk, seed_scored_chunk

pytestmark = pytest.mark.usefixtures("keyring_store")

OLD_MODEL = "bge-m3:latest"
NEW_MODEL = "qwen3-embedding:0.6b"


def _store_indexed_with(qdrant: Any, embedder: Any, model: str) -> None:
    """Hold a point of `model` in the collection, and give the embedder another model."""
    seed_chunk(qdrant, embedder, "def old(): pass", file_path="existing.py", embedding_model=model)
    embedder.model = NEW_MODEL


def test_a_collection_refuses_an_index_run_with_a_different_model_and_keeps_its_points(
    tmp_path: Path, qdrant: Any, embedder: Any
) -> None:
    (tmp_path / "main.py").write_text("def hello(): pass\n", encoding="utf-8")
    _store_indexed_with(qdrant, embedder, OLD_MODEL)
    qdrant.calls.clear()
    indexer = WorkspaceIndexer(
        qdrant=qdrant, embedder=embedder, collection="devops_rag", cache_dir=tmp_path / ".cache"
    )

    with pytest.raises(EmbeddingsError) as exc_info:
        indexer.index_workspace(tmp_path, project="p", visibility="public")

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
    assert len(qdrant.collections["devops_rag"]) == 1


def test_two_mismatched_searches_read_the_collection_twice(qdrant: Any, embedder: Any) -> None:
    _store_indexed_with(qdrant, embedder, OLD_MODEL)
    retriever = SemanticRetriever(
        qdrant=qdrant,
        embedder=embedder,
        collection="devops_rag",
    )

    with pytest.raises(EmbeddingsError) as exc_info:
        retriever.search("test query")
    err = exc_info.value
    assert (err.is_transient, OLD_MODEL in str(err), NEW_MODEL in str(err)) == (False, True, True)

    with pytest.raises(EmbeddingsError) as raised:
        retriever.search("test query again")
    assert raised.value.error_code == "EMBEDDINGS_ERROR"
    assert [call[0] for call in qdrant.calls].count("scroll_points") == 2


def test_a_search_accepts_a_collection_rebuilt_with_a_new_model(qdrant: Any, embedder: Any) -> None:
    embedder.model = OLD_MODEL
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=OLD_MODEL)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")

    retriever.search("first query")
    qdrant.collections["devops_rag"].clear()
    embedder.model = NEW_MODEL
    seed_chunk(qdrant, embedder, "def b(): pass", embedding_model=NEW_MODEL)

    retriever.search("second query")

    names = [call[0] for call in qdrant.calls]
    assert (names.count("scroll_points"), names.count("search_points")) == (2, 2)


def test_a_search_with_the_old_model_after_a_rebuild_raises(qdrant: Any, embedder: Any) -> None:
    embedder.model = OLD_MODEL
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=OLD_MODEL)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    retriever.search("first query")

    qdrant.collections["devops_rag"].clear()
    embedder.model = NEW_MODEL
    seed_chunk(qdrant, embedder, "def b(): pass", embedding_model=NEW_MODEL)
    retriever.search("second query")

    embedder.model = OLD_MODEL
    with pytest.raises(EmbeddingsError) as exc_info:
        retriever.search("stale model query")

    err = exc_info.value
    assert (
        err.details["collection_model"],
        err.details["configured_model"],
        NEW_MODEL in str(err),
        OLD_MODEL in str(err),
    ) == (NEW_MODEL, OLD_MODEL, True, True)


def test_two_searches_with_one_model_read_the_collection_once(qdrant: Any, embedder: Any) -> None:
    embedder.model = OLD_MODEL
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=OLD_MODEL)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")

    retriever.search("first query")
    retriever.search("second query")

    assert [call[0] for call in qdrant.calls].count("scroll_points") == 1


def test_a_search_accepts_a_cleared_collection(qdrant: Any, embedder: Any) -> None:
    embedder.model = OLD_MODEL
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=OLD_MODEL)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    retriever.search("first query")

    qdrant.collections["devops_rag"].clear()
    embedder.model = NEW_MODEL

    assert retriever.search("after clear") == []


@pytest.mark.parametrize("held", ["no collection", "empty collection"])
def test_a_search_that_finds_no_recorded_model_checks_the_model_again_on_the_next_search(
    qdrant: Any, embedder: Any, held: str
) -> None:
    """A collection that is missing or empty records no model, so the check holds nothing back:
    a process that lives on, such as the Service, reports the mismatch after the index is built
    with another model."""
    if held == "empty collection":
        qdrant.ensure_collection("devops_rag", 4)
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    with contextlib.suppress(QdrantCollectionNotFoundError):
        retriever.search("test query")
    _store_indexed_with(qdrant, embedder, OLD_MODEL)

    with pytest.raises(EmbeddingsError, match="embedding model mismatch"):
        retriever.search("test query")


def test_the_searches_with_one_vector_share_the_embedding_and_the_check_of_the_model(
    qdrant: Any, embedder: Any
) -> None:
    """The collection records no model, so no check is cached. `embed` checks it, and the searches
    with its vector ask for no embedding and check nothing again (#9698)."""
    _store_indexed_with(qdrant, embedder, "")
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    embedder.calls.clear()
    qdrant.calls.clear()

    vector = retriever.embed("def old(): pass")
    found = [retriever.search("def old(): pass", query_vector=vector) for _ in range(2)]

    assert [[hit.chunk.file_path for hit in hits] for hits in found] == [["existing.py"]] * 2
    assert embedder.calls == [(["def old(): pass"], True)]
    reads = [call[0] for call in qdrant.calls if call[0] in {"scroll_points", "search_points"}]
    assert reads == ["scroll_points", "search_points", "search_points"]


def test_two_servers_with_one_label_are_checked_against_their_own_model(
    qdrant: Any, embedder: Any
) -> None:
    """The second server is checked against its own model, not skipped or compared with the first."""
    from tests.support.fakes.qdrant import FakeQdrantClient

    other = FakeQdrantClient()
    other.base_url = "http://example.com:6334"
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=embedder.model)
    seed_chunk(other, embedder, "def a(): pass", embedding_model="other-model")

    SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag").search("query")
    with pytest.raises(EmbeddingsError, match="embedding model mismatch"):
        SemanticRetriever(qdrant=other, embedder=embedder, collection="devops_rag").search("query")


def test_hybrid_query_returns_fusion_order_without_weighted_reranking(
    qdrant: Any, embedder: Any
) -> None:
    """With `hybrid=True`, `SemanticRetriever` returns RRF fused order unchanged (#4965)."""
    query_vec = embedder.embed_query("target_symbol_name")
    seed_scored_chunk(
        qdrant,
        query_vec,
        0.95,
        "unrelated helper code",
        point_id="high_dense",
        file_path="src/high_dense.py",
        embedding_model=embedder.model,
    )
    seed_scored_chunk(
        qdrant,
        query_vec,
        0.30,
        "def target_symbol_name(): pass",
        point_id="exact_symbol",
        file_path="src/exact_symbol.py",
        embedding_model=embedder.model,
    )
    retriever = SemanticRetriever(
        qdrant=qdrant, embedder=embedder, collection="devops_rag", default_top_k=2
    )

    ranked = retriever.search("target_symbol_name", hybrid=True)

    assert [r.chunk.id for r in ranked] == ["exact_symbol", "high_dense"]


def test_retriever_refuses_rerank_and_keeps_hybrid(qdrant: Any, embedder: Any) -> None:
    """`SemanticRetriever` rejects removed `rerank`/`reranker` arguments and keeps `hybrid` (#4965)."""
    retriever = SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag")
    seed_chunk(qdrant, embedder, "def a(): pass", embedding_model=embedder.model)

    reranker_kwargs: dict[str, Any] = {"reranker": object()}
    rerank_kwargs: dict[str, Any] = {"rerank": True}
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'reranker'"):
        SemanticRetriever(
            qdrant=qdrant, embedder=embedder, collection="devops_rag", **reranker_kwargs
        )
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'rerank'"):
        retriever.search("a", **rerank_kwargs)
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'rerank'"):
        retriever.retrieve_context("a", **rerank_kwargs)

    results = retriever.search("a", hybrid=True)
    assert len(results) == 1
