"""Server-side Qdrant dense + BM25 RRF fusion and mandatory visibility (#4971)."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, cast

import pytest
from qdrant_client import models as qmodels

from devops_cli.ai.rag import indexer as indexer_mod
from devops_cli.ai.rag import retriever as retriever_mod
from devops_cli.ai.rag.indexer import _build_chunk_point, _extract_collection_vector_size
from devops_cli.ai.rag.models import CodeChunk
from devops_cli.ai.rag.qdrant import QdrantClient
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.config.constants import CONST_RAG_RESULT_PAYLOAD_FIELDS
from devops_cli.exceptions import ValidationError
from devops_cli.telemetry.repo_context import repo_scope
from tests.support.fakes.qdrant import serving_qdrant

pytestmark = [
    pytest.mark.usefixtures("keyring_store"),
    pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection"),
]


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_indexer_and_retriever_do_not_import_client_bm25_or_fastembed() -> None:
    indexer_imports = _imported_modules(Path(indexer_mod.__file__))
    retriever_imports = _imported_modules(Path(retriever_mod.__file__))

    assert all("fastembed" not in name and "lexical" not in name for name in indexer_imports)
    assert all("fastembed" not in name and "lexical" not in name for name in retriever_imports)


def test_collection_schema_defines_dense_bm25_hnsw_quantization_and_indexes() -> None:
    with serving_qdrant() as served:
        QdrantClient(served.url, api_key="test-key", timeout=5.0).ensure_collection(
            "devops_rag_20261204", 1024
        )

    put_coll = next(
        body for method, path, body in served.bodies if method == "PUT" and "/index" not in path
    )
    assert put_coll["vectors"]["dense"] == {"size": 1024, "distance": "Cosine"}
    assert put_coll["sparse_vectors"]["bm25"] == {"modifier": "idf"}
    assert put_coll["hnsw_config"] == {"m": 16, "ef_construct": 100}
    assert put_coll["quantization_config"] == {
        "scalar": {"type": "int8", "quantile": 0.99, "always_ram": True}
    }

    index_schemas = {
        body["field_name"]: body["field_schema"]
        for method, path, body in served.bodies
        if method == "PUT" and "/index" in path
    }
    for field_name in ("category", "language", "symbol_names"):
        assert index_schemas[field_name] == "keyword"


def test_build_chunk_point_requires_visibility_and_attaches_bm25_document() -> None:
    missing = CodeChunk(
        id="c1",
        file_path="src/app.py",
        start_line=1,
        end_line=5,
        content="def handler(): pass",
        visibility="",
    )
    with pytest.raises(ValidationError, match="visibility"):
        _build_chunk_point(missing, [0.1, 0.2, 0.3, 0.4])

    valid = CodeChunk(
        id="c1",
        file_path="src/app.py",
        start_line=1,
        end_line=5,
        content="def handler(): pass",
        visibility="public",
    )
    point = _build_chunk_point(valid, [0.1, 0.2, 0.3, 0.4])
    assert point["payload"]["visibility"] == "public"
    assert point["vector"]["dense"] == [0.1, 0.2, 0.3, 0.4]
    assert isinstance(point["vector"]["bm25"], qmodels.Document)
    assert point["vector"]["bm25"].model == "qdrant/bm25"
    assert point["vector"]["bm25"].text == "def handler(): pass"


def test_retriever_sends_single_fused_query_with_explicit_rrf_k_61(embedder: Any) -> None:
    with serving_qdrant(collections=["devops_rag"]) as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        retriever = SemanticRetriever(
            qdrant=client, embedder=embedder, collection="devops_rag", default_top_k=5
        )
        with repo_scope("org/a"):
            retriever.search("_set_cached", language="python", category="code")

    queries = [
        (path, body)
        for method, path, body in served.bodies
        if method == "POST" and path.endswith("/points/query")
    ]
    assert len(queries) == 1
    path, body = queries[0]
    assert path == "/collections/devops_rag/points/query"
    assert body["limit"] == 5
    assert body.get("score_threshold") is None
    assert body["query"] == {"rrf": {"k": 61}}

    prefetches = body["prefetch"]
    assert len(prefetches) == 2
    assert prefetches[0]["using"] == "dense"
    assert prefetches[0]["limit"] == 100
    assert prefetches[1]["using"] == "bm25"
    assert prefetches[1]["limit"] == 100
    assert prefetches[1]["query"]["text"] == "_set_cached"
    assert prefetches[1]["query"]["model"] == "qdrant/bm25"
    assert prefetches[0]["filter"] == prefetches[1]["filter"]


def test_the_retriever_sends_the_access_rule_nested_in_each_prefetch_and_the_result_fields_only(
    embedder: Any,
) -> None:
    """A search for the task repository `org/a` over the real client: the `should` of the access
    rule sits inside `must` of both prefetches, the narrowing conditions beside it, and the answer
    holds the payload keys that the reader uses, not the whole payload."""
    with serving_qdrant(collections=["devops_rag"]) as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        retriever = SemanticRetriever(
            qdrant=client, embedder=embedder, collection="devops_rag", default_top_k=5
        )
        with repo_scope("org/a"):
            retriever.search("_set_cached", project="org/a", language="python")

    body = _fused_query_body(served)
    expected_filter = {
        "must": [
            {
                "should": [
                    {"key": "visibility", "match": {"value": "public"}},
                    {"key": "project_name", "match": {"value": "org/a"}},
                ]
            },
            {"key": "project_name", "match": {"value": "org/a"}},
            {"key": "language", "match": {"value": "python"}},
        ],
        "must_not": [{"key": "default_excluded", "match": {"value": True}}],
    }
    assert [prefetch["filter"] for prefetch in body["prefetch"]] == [expected_filter] * 2
    assert body["with_payload"] == {"include": list(CONST_RAG_RESULT_PAYLOAD_FIELDS)}


def test_extract_collection_vector_size_supports_legacy_and_named_dense() -> None:
    assert (
        _extract_collection_vector_size({"config": {"params": {"vectors": {"size": 768}}}}) == 768
    )
    assert (
        _extract_collection_vector_size(
            {"config": {"params": {"vectors": {"dense": {"size": 1024}}}}}
        )
        == 1024
    )
    assert _extract_collection_vector_size({}) is None


def test_upsert_named_dense_and_bm25_points_over_rest() -> None:
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        count = client.upsert_points(
            "devops_rag",
            [
                {
                    "id": "pt-1",
                    "vector": {
                        "dense": [0.1, 0.2, 0.3],
                        "bm25": {"text": "def handle(): pass", "model": "qdrant/bm25"},
                    },
                    "payload": {"file_path": "app.py", "visibility": "public"},
                }
            ],
        )

    assert count == 1
    upserts = [
        body
        for method, path, body in served.bodies
        if method == "PUT" and path.split("?")[0].endswith("/points")
    ]
    assert len(upserts) == 1
    point_vec = upserts[0]["points"][0]["vector"]
    assert point_vec["dense"] == [0.1, 0.2, 0.3]
    assert point_vec["bm25"]["text"] == "def handle(): pass"
    assert point_vec["bm25"]["model"] == "qdrant/bm25"


def _fused_query_body(served: Any) -> dict[str, Any]:
    """The JSON body of the one fusion query that the server received."""
    (body,) = [
        body
        for method, path, body in served.bodies
        if method == "POST" and path.endswith("/points/query")
    ]
    return cast(dict[str, Any], body)


def test_the_access_filter_is_nested_inside_both_prefetches_of_the_fusion_query() -> None:
    """A `should` beside a `must`, or on the root of the query, is OR-merged with the `should` of
    a prefetch (qdrant/qdrant#10594), so each prefetch holds the `should` inside its `must`."""
    access = {
        "any_of": [{"visibility": "public"}, {"project_name": "org/a"}],
        "language": "go",
        "must_not": {"default_excluded": True},
    }
    with serving_qdrant() as served:
        QdrantClient(served.url, api_key="test-key", timeout=5.0).search_points(
            "devops_rag", [0.1, 0.2, 0.3, 0.4], limit=5, filter_payload=access, query_text="retry"
        )

    body = _fused_query_body(served)
    expected = {
        "must": [
            {
                "should": [
                    {"key": "visibility", "match": {"value": "public"}},
                    {"key": "project_name", "match": {"value": "org/a"}},
                ]
            },
            {"key": "language", "match": {"value": "go"}},
        ],
        "must_not": [{"key": "default_excluded", "match": {"value": True}}],
    }
    assert [prefetch["filter"] for prefetch in body["prefetch"]] == [expected, expected]
    assert [prefetch["using"] for prefetch in body["prefetch"]] == ["dense", "bm25"]
    assert "should" not in body.get("filter", {})


def test_a_dense_only_search_sends_the_access_filter_as_the_query_filter() -> None:
    access = {"any_of": [{"visibility": "public"}]}
    with serving_qdrant() as served:
        QdrantClient(served.url, api_key="test-key", timeout=5.0).search_points(
            "devops_rag", [0.1, 0.2, 0.3, 0.4], limit=5, filter_payload=access
        )

    body = _fused_query_body(served)
    assert body["filter"] == {
        "must": [{"should": [{"key": "visibility", "match": {"value": "public"}}]}]
    }
    assert "prefetch" not in body


def test_a_search_asks_for_the_listed_payload_keys_only() -> None:
    with serving_qdrant() as served:
        QdrantClient(served.url, api_key="test-key", timeout=5.0).search_points(
            "devops_rag",
            [0.1, 0.2, 0.3, 0.4],
            limit=5,
            query_text="retry",
            with_payload=["file_path", "content"],
        )

    assert _fused_query_body(served)["with_payload"] == {"include": ["file_path", "content"]}


def test_a_search_asks_for_the_whole_payload_by_default() -> None:
    with serving_qdrant() as served:
        QdrantClient(served.url, api_key="test-key", timeout=5.0).search_points(
            "devops_rag", [0.1, 0.2, 0.3, 0.4], limit=5, query_text="retry"
        )

    assert _fused_query_body(served)["with_payload"] is True
