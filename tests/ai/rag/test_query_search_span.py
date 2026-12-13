"""A query searches the single unified collection under the query trace span."""

from __future__ import annotations

from typing import Any

import pytest

from devops_cli.ai.rag.qdrant import QdrantClient
from devops_cli.ai.rag.retriever import SemanticRetriever
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.qdrant import serving_qdrant

pytestmark = [
    pytest.mark.usefixtures("keyring_store"),
    pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection"),
]


def test_the_collection_search_span_stays_under_the_query_span(
    embedder: Any, otlp: FakeCollector
) -> None:
    """The single Qdrant search span is a child of the query span."""
    with serving_qdrant(collections=["devops_rag"]) as served:
        qdrant = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        SemanticRetriever(qdrant=qdrant, embedder=embedder, collection="devops_rag").search(
            "retry policy"
        )

    spans = otlp.spans
    (query_span,) = [span for span in spans if span.name == "ai.rag.search"]
    assert [
        (span.trace_id, span.parent_span_id)
        for span in spans
        if span.name == "ai.rag.qdrant_search"
    ] == [(query_span.trace_id, query_span.span_id)]
