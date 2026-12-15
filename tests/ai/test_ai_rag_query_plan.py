"""`plan_ai_rag_query`: the dry-run plan of `devops ai rag query` is the request that a search sends.

The plan once showed a dense-only body with a score threshold, which the hybrid search never sends
(#9636). These cases hold the plan against the request that `SemanticRetriever.search` makes over
the Qdrant fake, and against the shape of the access filter that the design of #9636 fixes.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.ai.ai_plans import plan_ai_rag_ingest, plan_ai_rag_query
from devops_cli.ai.rag.indexer import rag_collection_name
from devops_cli.ai.rag.qdrant import build_payload_filter
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.telemetry.repo_context import repo_scope
from tests.support.fakes.embeddings import FakeEmbedder
from tests.support.fakes.qdrant import FakeQdrantClient

QUERY = "find the retry helper"
DEFAULT_EXCLUDED = {"must_not": [{"key": "default_excluded", "match": {"value": True}}]}
PUBLIC = {"key": "visibility", "match": {"value": "public"}}


def _plan_body(query: str = QUERY, **options: Any) -> dict[str, Any]:
    """The body of the query request in the plan: the embedding request comes first, the query
    of the collection second."""
    requests = plan_ai_rag_query(query, **options)
    assert [request.method for request in requests] == ["POST", "POST"]
    return json.loads(requests[1].stdin or "{}")  # type: ignore[no-any-return]


def test_the_plan_holds_the_two_prefetches_the_fusion_and_no_score_threshold(
    config: Callable[..., Path],
) -> None:
    """The body has a dense and a `content` text prefetch with the same filter, weighted RRF,
    the limit of the result and the include-list of the payload. It holds no score threshold,
    because the fused score of a hybrid search has no absolute meaning."""
    config(qdrant={"url": "https://qdrant.example.com", "collection_prefix": "demo"})

    body = _plan_body(top_k=3)
    requests = plan_ai_rag_query(QUERY, top_k=3)

    assert requests[1].target == "https://qdrant.example.com/collections/demo_rag/points/query"
    assert "qdrant/bm25" not in json.dumps(body)
    assert (
        [(p["using"], p["limit"]) for p in body["prefetch"]],
        body["prefetch"][1]["query"],
        body["query"],
        body["limit"],
        "score_threshold" in json.dumps(body),
        body["prefetch"][0]["filter"] == body["prefetch"][1]["filter"],
        "content" in body["with_payload"]["include"],
        "embedding_model" in body["with_payload"]["include"],
    ) == (
        [("dense", 100), ("content", 100)],
        {"text": QUERY},
        {"rrf": {"k": 61, "weights": [1.0, 1.0]}},
        5,
        False,
        True,
        True,
        False,
    )


def test_the_plan_adds_a_third_identifier_prefetch_with_higher_weight(
    config: Callable[..., Path],
) -> None:
    """A query with a code identifier adds a third text prefetch on `content` weighted above lexical (#9901)."""
    config(qdrant={"url": "https://qdrant.example.com", "collection_prefix": "demo"})

    body = _plan_body("exact_identifier", top_k=3)

    assert "qdrant/bm25" not in json.dumps(body)
    assert [(p["using"], p["limit"]) for p in body["prefetch"]] == [
        ("dense", 100),
        ("content", 100),
        ("content", 100),
    ]
    assert body["prefetch"][1]["query"] == {"text": "exact_identifier"}
    assert body["prefetch"][2]["query"] == {"text": "exact_identifier"}
    assert (
        body["prefetch"][0]["filter"]
        == body["prefetch"][1]["filter"]
        == body["prefetch"][2]["filter"]
    )
    weights = body["query"]["rrf"]["weights"]
    assert len(weights) == 3
    assert weights[2] > weights[1]


def test_the_plan_filter_shows_public_points_only_without_a_task_repository() -> None:
    """With no task repository the access group holds the public branch alone, nested in `must`."""
    body = _plan_body()

    assert body["prefetch"][0]["filter"] == {"must": [{"should": [PUBLIC]}], **DEFAULT_EXCLUDED}


def test_the_plan_filter_adds_the_task_repository_and_the_narrowing_conditions() -> None:
    """The task repository of the run joins the public branch inside the nested group. `project`,
    `language` and `category` each join by AND, so they cannot widen the access."""
    with repo_scope("owner/closed"):
        body = _plan_body(project="owner/open", language="python", category="docs")

    must = body["prefetch"][1]["filter"]["must"]
    assert must[0] == {
        "should": [PUBLIC, {"key": "project_name", "match": {"value": "owner/closed"}}]
    }
    assert {(c["key"], c["match"]["value"]) for c in must[1:]} == {
        ("project_name", "owner/open"),
        ("language", "python"),
        ("category", "docs"),
    }


@pytest.mark.parametrize("repo", [None, "owner/closed"])
def test_the_plan_is_the_request_that_a_search_sends(
    qdrant: FakeQdrantClient, embedder: FakeEmbedder, repo: str | None
) -> None:
    """The plan body equals the request of a real search: the filter, the prefetch and fusion
    settings, the limit and the payload include-list that the retriever gave to the client."""
    qdrant.ensure_collection(rag_collection_name(), embedder.dimension)
    options: dict[str, Any] = {
        "project": "owner/open",
        "language": "python",
        "category": "code",
        "file_filter": "src/retry.py",
    }
    with repo_scope(repo):
        SemanticRetriever(qdrant, embedder, collection=rag_collection_name()).search(
            QUERY, top_k=3, **options
        )
        body = _plan_body(top_k=3, **options)

    sent = next(call for call in qdrant.calls if call[0] == "search_points")[2]
    query_filter = build_payload_filter(sent["filter_payload"])
    assert query_filter is not None
    expected_filter = query_filter.model_dump(exclude_none=True)
    assert body == {
        "prefetch": [
            {
                "query": "<query-vector>",
                "using": "dense",
                "limit": sent["prefetch_limit"],
                "filter": expected_filter,
            },
            {
                "query": {"text": sent["query_text"]},
                "using": "content",
                "limit": sent["prefetch_limit"],
                "filter": expected_filter,
            },
        ],
        "query": {"rrf": {"k": sent["rrf_k"], "weights": [1.0, 1.0]}},
        "limit": sent["limit"],
        "with_payload": {"include": list(sent["with_payload"])},
    }


def test_the_ingest_plan_counts_the_points_of_a_repository_by_the_key_project_name(
    config: Callable[..., Path],
) -> None:
    """The count request of the dry run filters the key that each point holds, `project_name`, so
    the plan shows a request that finds the points of the repository."""
    config(qdrant={"url": "https://qdrant.example.com"})

    counts = [
        json.loads(request.stdin or "{}")
        for request in plan_ai_rag_ingest(["owner/repo"])
        if request.target.endswith("/points/count")
    ]

    assert counts == [
        {"filter": {"must": [{"key": "project_name", "match": {"value": "owner/repo"}}]}}
    ]
