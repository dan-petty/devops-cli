"""Contract suite for Qdrant client over real local mode and shared fake (#1317)."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient as NativeQdrantClient

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.qdrant import QdrantClient, QdrantClientError, QdrantProtocol
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.qdrant import FakeQdrantClient, serving_qdrant

pytestmark = pytest.mark.usefixtures("keyring_store")

_EXPIRED = "2026-01-01T00:00:00+00:00"
_NOW = "2026-06-01T00:00:00+00:00"
_LIVE = "2027-01-01T00:00:00+00:00"


@pytest.fixture
def memory_qdrant_client() -> QdrantClient:
    """A real QdrantClient wrapper running over native in-memory local mode."""
    native = NativeQdrantClient(location=":memory:")
    return QdrantClient("http://localhost:6333", client=native, allow_private_network=True)


@pytest.fixture(params=["native", "fake"])
def contract_client(
    request: pytest.FixtureRequest, memory_qdrant_client: QdrantClient
) -> QdrantProtocol:
    """One client of the contract: the real wrapper over local mode, and the shared fake."""
    if request.param == "fake":
        return FakeQdrantClient()
    return memory_qdrant_client


def test_qdrant_protocol_and_fake() -> None:
    fake = FakeQdrantClient()
    assert isinstance(fake, QdrantProtocol)
    assert fake.ensure_collection("c1", 4) is True
    fake.upsert_points(
        "c1",
        [{"id": "p1", "vector": [1.0, 0.0, 0.0, 0.0], "payload": {"file": "a.py"}}],
    )
    points = fake.scroll_points("c1")
    assert len(points) == 1
    assert points[0]["id"] == "p1"
    assert fake.count_points("c1", {"file": "a.py"}) == 1


def test_qdrant_fixture(qdrant: FakeQdrantClient) -> None:
    from devops_cli.ai.rag.indexer import resolve_qdrant_client

    client = resolve_qdrant_client()
    assert client is qdrant
    assert client.is_alive() is True


def test_qdrant_is_alive(memory_qdrant_client: QdrantClient) -> None:
    assert memory_qdrant_client.is_alive() is True


def test_qdrant_collections(memory_qdrant_client: QdrantClient) -> None:
    assert memory_qdrant_client.ensure_collection("devops_code", vector_size=4) is True
    assert memory_qdrant_client.ensure_collection("devops_docs", vector_size=4) is True
    colls = memory_qdrant_client.list_collections()
    assert "devops_code" in colls
    assert "devops_docs" in colls


def test_qdrant_upsert_and_search(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("devops_code", vector_size=4)

    p1 = {
        "id": "1",
        "vector": [1.0, 0.0, 0.0, 0.0],
        "payload": {"file_path": "src/main.py", "kind": "code"},
    }
    p2 = {
        "id": "2",
        "vector": [0.0, 1.0, 0.0, 0.0],
        "payload": {"file_path": "src/utils.py", "kind": "code"},
    }
    upserted = memory_qdrant_client.upsert_points("devops_code", [p1, p2])
    assert upserted == 2

    # Query closest to p1
    results = memory_qdrant_client.search_points(
        "devops_code", query_vector=[0.9, 0.1, 0.0, 0.0], limit=2
    )
    assert len(results) == 2
    assert results[0]["payload"]["file_path"] == "src/main.py"
    assert results[0]["score"] > results[1]["score"]

    # Filter by payload
    filtered = memory_qdrant_client.search_points(
        "devops_code",
        query_vector=[0.0, 1.0, 0.0, 0.0],
        filter_payload={"file_path": "src/utils.py"},
        limit=5,
    )
    assert len(filtered) == 1
    assert filtered[0]["payload"]["file_path"] == "src/utils.py"


def test_qdrant_count_and_scroll(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("devops_code", vector_size=4)
    p1 = {"id": "1", "vector": [0.1, 0.2, 0.3, 0.4], "payload": {"project": "devops"}}
    p2 = {"id": "2", "vector": [0.5, 0.6, 0.7, 0.8], "payload": {"project": "other"}}
    memory_qdrant_client.upsert_points("devops_code", [p1, p2])

    assert memory_qdrant_client.count_points("devops_code") == 2
    pts = memory_qdrant_client.scroll_points("devops_code", limit=1)
    assert len(pts) == 1


def test_qdrant_delete_points_by_files_and_project(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("devops_code", vector_size=4)
    p1 = {
        "id": "1",
        "vector": [0.1, 0.2, 0.3, 0.4],
        "payload": {"file_path": "src/main.py", "project_name": "devops"},
    }
    p2 = {
        "id": "2",
        "vector": [0.5, 0.6, 0.7, 0.8],
        "payload": {"file_path": "src/lib.py", "project_name": "other"},
    }
    memory_qdrant_client.upsert_points("devops_code", [p1, p2])

    assert memory_qdrant_client.delete_points_by_files("devops_code", ["src/main.py"]) is True
    assert memory_qdrant_client.count_points("devops_code") == 1

    assert memory_qdrant_client.delete_points_by_project("devops_code", "other") is True
    assert memory_qdrant_client.count_points("devops_code") == 0


def test_qdrant_delete_collection(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("temp_col", vector_size=4)
    assert memory_qdrant_client.delete_collection("temp_col") is True
    assert "temp_col" not in memory_qdrant_client.list_collections()


def test_qdrant_upsert_dimension_mismatch_fails_without_recreating(
    memory_qdrant_client: QdrantClient,
) -> None:
    memory_qdrant_client.ensure_collection("mismatch_col", vector_size=4)
    points = [{"id": "1", "vector": [0.1] * 8, "payload": {"file_path": "src/main.py"}}]
    with pytest.raises(EmbeddingsError) as exc_info:
        memory_qdrant_client.upsert_points("mismatch_col", points)

    assert exc_info.value.is_transient is False
    assert "4" in str(exc_info.value)
    assert "8" in str(exc_info.value)


def test_qdrant_search_dimension_mismatch_raises_permanent_error(
    memory_qdrant_client: QdrantClient,
) -> None:
    memory_qdrant_client.ensure_collection("search_mismatch_col", vector_size=4)
    with pytest.raises(EmbeddingsError) as exc_info:
        memory_qdrant_client.search_points("search_mismatch_col", query_vector=[0.1] * 8, limit=5)

    assert exc_info.value.is_transient is False


def test_qdrant_unreachable_server_raises_qdrant_client_error(
    refusing_port: int, clock: ClockFake
) -> None:
    native = NativeQdrantClient(
        url=f"http://127.0.0.1:{refusing_port}", timeout=0.01, check_compatibility=False
    )
    client = QdrantClient(
        f"http://127.0.0.1:{refusing_port}", client=native, timeout=0.01, allow_private_network=True
    )
    with pytest.raises(QdrantClientError) as raised:
        client.list_collections()
    assert raised.value.error_code == "DEVOPS_CLI_ERROR"


def test_delete_points_by_expiry(contract_client: QdrantProtocol) -> None:
    contract_client.ensure_collection("reseach", vector_size=4)
    contract_client.upsert_points(
        "reseach",
        [
            {"id": "expired", "vector": [1.0, 0.0, 0.0, 0.0], "payload": {"expiry": _EXPIRED}},
            {"id": "live", "vector": [0.0, 1.0, 0.0, 0.0], "payload": {"expiry": _LIVE}},
        ],
    )

    assert contract_client.delete_points_by_expiry("reseach", _NOW) is True

    remaining = contract_client.scroll_points("reseach", limit=10)
    assert [point["payload"]["expiry"] for point in remaining] == [_LIVE]


def test_search_skips_a_point_whose_expiry_passed(contract_client: QdrantProtocol) -> None:
    contract_client.ensure_collection("reseach", vector_size=4)
    contract_client.upsert_points(
        "reseach",
        [
            {"id": "expired", "vector": [1.0, 0.0, 0.0, 0.0], "payload": {"expiry": _EXPIRED}},
            {"id": "live", "vector": [0.6, 0.8, 0.0, 0.0], "payload": {"expiry": _LIVE}},
        ],
    )

    hits = contract_client.search_points(
        "reseach",
        [1.0, 0.0, 0.0, 0.0],
        limit=10,
        filter_payload={"must_range": {"expiry": {"gt": _NOW}}},
    )

    assert [hit["payload"]["expiry"] for hit in hits] == [_LIVE]


def test_a_scroll_ordered_by_indexed_at_gives_the_newest_point_first(
    contract_client: QdrantProtocol,
) -> None:
    """Qdrant orders the scroll by the payload value and leaves out a point with no value (#6774)."""
    old, new = "2026-11-22T04:26:15.426174+00:00", "2026-11-22T14:31:05.512000+00:00"
    contract_client.ensure_collection("docs", vector_size=4)
    contract_client.upsert_points(
        "docs",
        [
            {"id": "old", "vector": [1.0, 0.0, 0.0, 0.0], "payload": {"indexed_at": old}},
            {"id": "none", "vector": [0.0, 1.0, 0.0, 0.0], "payload": {"file_path": "a.py"}},
            {"id": "new", "vector": [0.0, 0.0, 1.0, 0.0], "payload": {"indexed_at": new}},
        ],
    )

    newest = contract_client.scroll_points("docs", limit=1, order_by="indexed_at", descending=True)
    oldest = contract_client.scroll_points("docs", limit=2, order_by="indexed_at")

    assert (
        [point["payload"]["indexed_at"] for point in newest],
        [point["payload"]["indexed_at"] for point in oldest],
    ) == ([new], [old, new])


def test_a_payload_scroll_reads_each_matching_point_page_by_page_with_only_the_named_keys(
    contract_client: QdrantProtocol,
) -> None:
    """Five points of one project come back over pages of two, with only the keys asked for."""
    contract_client.ensure_collection("code", vector_size=4)
    contract_client.upsert_points(
        "code",
        [
            {
                "id": f"{project}-{n}",
                "vector": [1.0, float(n), 0.0, 0.0],
                "payload": {
                    "file_path": f"{project}/f{n}.py",
                    "project_name": project,
                    "content": "def f(): pass",
                    **({"file_hash": f"h{n}"} if n % 2 else {}),
                },
            }
            for project in ("app", "other")
            for n in range(5)
        ],
    )

    payloads = contract_client.scroll_payloads(
        "code", {"project_name": "app"}, keys=("file_path", "file_hash"), page_size=2
    )

    assert sorted(payloads, key=lambda payload: payload["file_path"]) == [
        {"file_path": "app/f0.py"},
        {"file_path": "app/f1.py", "file_hash": "h1"},
        {"file_path": "app/f2.py"},
        {"file_path": "app/f3.py", "file_hash": "h3"},
        {"file_path": "app/f4.py"},
    ]


def test_a_payload_scroll_of_a_missing_collection_reads_no_point(
    contract_client: QdrantProtocol,
) -> None:
    payloads = contract_client.scroll_payloads("missing", keys=("file_path",), page_size=2)

    assert list(payloads) == []


def test_qdrant_must_not_list_filter(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("filter_col", vector_size=4)
    p1 = {
        "id": "1",
        "vector": [1.0, 0.0, 0.0, 0.0],
        "payload": {"file_path": "a.py", "visibility": "public"},
    }
    p2 = {
        "id": "2",
        "vector": [0.0, 1.0, 0.0, 0.0],
        "payload": {"file_path": "b.py", "visibility": "private"},
    }
    memory_qdrant_client.upsert_points("filter_col", [p1, p2])

    res = memory_qdrant_client.search_points(
        "filter_col",
        query_vector=[0.0, 1.0, 0.0, 0.0],
        filter_payload={"must_not": [{"key": "visibility", "value": "private"}]},
        limit=5,
    )
    assert len(res) == 1
    assert res[0]["payload"]["file_path"] == "a.py"


def test_qdrant_set_payload(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("payload_col", vector_size=4)
    p1 = {
        "id": "1",
        "vector": [1.0, 0.0, 0.0, 0.0],
        "payload": {"file_path": "a.py", "visibility": "public"},
    }
    memory_qdrant_client.upsert_points("payload_col", [p1])

    # No filter returns True immediately
    assert (
        memory_qdrant_client.set_payload(
            "payload_col", {"visibility": "private"}, filter_payload=None
        )
        is True
    )

    # Set payload on matching points
    updated = memory_qdrant_client.set_payload(
        "payload_col",
        {"visibility": "private"},
        filter_payload={"file_path": "a.py"},
    )
    assert updated is True
    points = memory_qdrant_client.scroll_points("payload_col")
    assert len(points) == 1
    assert points[0]["payload"]["visibility"] == "private"


def test_qdrant_set_payload_errors(memory_qdrant_client: QdrantClient) -> None:
    # Not found collection returns False
    res = memory_qdrant_client.set_payload(
        "nonexistent_collection",
        {"visibility": "public"},
        filter_payload={"file_path": "a.py"},
    )
    assert res is False


def test_qdrant_set_payload_error_status_raises_qdrant_client_error(clock: ClockFake) -> None:
    """A non-404 Qdrant failure during set_payload raises QdrantClientError over serving_qdrant."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, timeout=5.0)
        client.ensure_collection("any_col", 2)
        served.error_statuses = [500]
        with pytest.raises(QdrantClientError) as exc_info:
            client.set_payload(
                "any_col", {"visibility": "public"}, filter_payload={"file_path": "a.py"}
            )
    assert "Set payload failed" in str(exc_info.value)
