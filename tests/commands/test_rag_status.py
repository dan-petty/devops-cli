"""`devops ai rag status`: the points, the model, the dimension and the index time of each
collection, over the Qdrant fake."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from devops_cli.ai.rag.qdrant import QdrantClientError, install_qdrant_client, reset_qdrant_client
from devops_cli.config.defaults import DEFAULT_RAG_RESEARCH_COLLECTION
from tests.support.fakes.qdrant import FakeQdrantClient

pytestmark = pytest.mark.usefixtures("keyring_store")

_RAG_STATUS = ("ai", "rag", "status")


def _point(point_id: str, indexed_at: str) -> dict[str, Any]:
    """A point of `devops_rag` that an index run wrote at `indexed_at`."""
    return {
        "id": point_id,
        "vector": [0.1] * 4,
        "payload": {
            "embedding_model": "bge-small-en-v1.5",
            "indexed_at": indexed_at,
        },
    }


def _collection_row(output: str, name: str) -> list[str]:
    """The cells of the row of `name` in the collections table of `rag status`, split at spaces."""
    return next(line.split() for line in output.splitlines() if line.split()[:1] == [name])


def test_status_displays_points_embedding_model_dimension_and_index_time(
    cli: Callable[..., Any], qdrant: Any, embedder: Any, config: Any
) -> None:
    config(qdrant={"url": "http://example.com:6333"})
    qdrant.ensure_collection("devops_rag", vector_size=384)
    qdrant.vector_sizes["devops_rag"] = 384
    qdrant.collections["devops_rag"] = [
        _point("1", "2026-10-11T12:00:00Z"),
        *({"id": str(n), "vector": [0.1] * 4, "payload": {}} for n in range(2, 101)),
    ]

    result = cli(*_RAG_STATUS)

    assert result.exit_code == 0
    assert "Qdrant Version" in result.output
    assert "1.20.0" in result.output
    assert _collection_row(result.output, "devops_rag") == [
        "devops_rag",
        "100",
        "bge-small-en-v1.5",
        "384",
        "2026-10-11",
        "12:00:00",
        "ok",
    ]


def test_status_shows_the_time_of_the_newest_point(
    cli: Callable[..., Any], qdrant: Any, embedder: Any, config: Any
) -> None:
    """An index run writes only the chunks that changed, so the first point can be old (#6774)."""
    config(qdrant={"url": "http://example.com:6333"})
    qdrant.collections["devops_rag"] = [
        _point("1", "2026-11-22T04:43:12.093718+00:00"),
        _point("2", "2026-11-22T14:31:05.512000+00:00"),
    ]

    result = cli(*_RAG_STATUS)

    assert (result.exit_code, _collection_row(result.output, "devops_rag")) == (
        0,
        [
            "devops_rag",
            "2",
            "bge-small-en-v1.5",
            "4",
            "2026-11-22",
            "14:31:05",
            "ok",
        ],
    )


def test_status_shows_no_index_time_when_qdrant_refuses_the_order(
    cli: Callable[..., Any], embedder: Any, config: Any
) -> None:
    """A collection with no datetime index of `indexed_at` refuses a scroll ordered by it."""

    class NoDatetimeIndexQdrant(FakeQdrantClient):
        def scroll_points(
            self, name: str, filter_payload: dict[str, Any] | None = None, **kwargs: Any
        ) -> list[dict[str, Any]]:
            if kwargs.get("order_by"):
                raise QdrantClientError("No range index for `order_by` key: `indexed_at`")
            return super().scroll_points(name, filter_payload, **kwargs)

    config(qdrant={"url": "http://example.com:6333"})
    fake = NoDatetimeIndexQdrant()
    fake.collections["devops_rag"] = [_point("1", "2026-11-22T04:43:12.093718+00:00")]
    install_qdrant_client(fake)
    try:
        result = cli(*_RAG_STATUS)
    finally:
        reset_qdrant_client()

    assert (result.exit_code, _collection_row(result.output, "devops_rag")) == (
        0,
        ["devops_rag", "1", "bge-small-en-v1.5", "4", "—", "ok"],
    )


def test_status_lists_the_research_collection_with_its_point_count(
    cli: Callable[..., Any], qdrant: Any, embedder: Any, config: Any
) -> None:
    """The status names the research collection and its point count (#3906)."""
    config(qdrant={"url": "http://example.com:6333"})
    qdrant.collections[DEFAULT_RAG_RESEARCH_COLLECTION] = [
        {
            "id": "7d1f2a1e-0f5b-5c1a-9a1b-2f5c1a9a1b2f",
            "vector": [0.1] * 4,
            "payload": {"source_url": "http://example.com/page", "text": "a fetched page"},
        }
    ]

    result = cli(*_RAG_STATUS)

    assert result.exit_code == 0
    assert f"{DEFAULT_RAG_RESEARCH_COLLECTION} (1 point)" in result.output


def test_status_shows_dash_version_when_qdrant_is_offline(
    cli: Callable[..., Any], embedder: Any, config: Any
) -> None:
    """When Qdrant is offline, `Qdrant Version` displays `—` and the command exits 0 (#9901)."""
    config(qdrant={"url": "http://example.com:6333"})
    offline = FakeQdrantClient(refusing=True)
    install_qdrant_client(offline)
    try:
        result = cli(*_RAG_STATUS)
    finally:
        reset_qdrant_client()

    assert result.exit_code == 0
    version_line = next(line for line in result.output.splitlines() if "Qdrant Version" in line)
    assert "—" in version_line


def test_status_plan_includes_root_version_endpoint(config: Any) -> None:
    """`plan_ai_rag_status` includes both `GET <url>/collections` and `GET <url>/` (#9901)."""
    from devops_cli.ai.ai_plans import plan_ai_rag_status

    config(qdrant={"url": "https://qdrant.example.com"})
    targets = [(req.method, req.target) for req in plan_ai_rag_status()]
    assert targets == [
        ("GET", "https://qdrant.example.com/collections"),
        ("GET", "https://qdrant.example.com/"),
    ]
