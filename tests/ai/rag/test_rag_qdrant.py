"""Contract suite for Qdrant client over real local mode and shared fake (#1317)."""

from __future__ import annotations

import pytest
from qdrant_client import QdrantClient as NativeQdrantClient

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.qdrant import (
    QdrantClient,
    QdrantClientError,
    QdrantCollectionNotFoundError,
    QdrantProtocol,
)
from devops_cli.exceptions import ValidationError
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
    assert memory_qdrant_client.ensure_collection("collection_a", vector_size=4) is True
    assert memory_qdrant_client.ensure_collection("collection_b", vector_size=4) is True
    colls = memory_qdrant_client.list_collections()
    assert "collection_a" in colls
    assert "collection_b" in colls


def test_qdrant_upsert_and_search(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("devops_rag", vector_size=4)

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
    upserted = memory_qdrant_client.upsert_points("devops_rag", [p1, p2])
    assert upserted == 2

    # Query closest to p1
    results = memory_qdrant_client.search_points(
        "devops_rag", query_vector=[0.9, 0.1, 0.0, 0.0], limit=2
    )
    assert len(results) == 2
    assert results[0]["payload"]["file_path"] == "src/main.py"
    assert results[0]["score"] > results[1]["score"]

    # Filter by payload
    filtered = memory_qdrant_client.search_points(
        "devops_rag",
        query_vector=[0.0, 1.0, 0.0, 0.0],
        filter_payload={"file_path": "src/utils.py"},
        limit=5,
    )
    assert len(filtered) == 1
    assert filtered[0]["payload"]["file_path"] == "src/utils.py"


def test_qdrant_count_and_scroll(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("devops_rag", vector_size=4)
    p1 = {"id": "1", "vector": [0.1, 0.2, 0.3, 0.4], "payload": {"project": "devops"}}
    p2 = {"id": "2", "vector": [0.5, 0.6, 0.7, 0.8], "payload": {"project": "other"}}
    memory_qdrant_client.upsert_points("devops_rag", [p1, p2])

    assert memory_qdrant_client.count_points("devops_rag") == 2
    pts = memory_qdrant_client.scroll_points("devops_rag", limit=1)
    assert len(pts) == 1


def test_qdrant_delete_points_by_files_and_project(memory_qdrant_client: QdrantClient) -> None:
    memory_qdrant_client.ensure_collection("devops_rag", vector_size=4)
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
    memory_qdrant_client.upsert_points("devops_rag", [p1, p2])

    assert memory_qdrant_client.delete_points_by_files("devops_rag", ["src/main.py"]) is True
    assert memory_qdrant_client.count_points("devops_rag") == 1

    assert memory_qdrant_client.delete_points_by_project("devops_rag", "other") is True
    assert memory_qdrant_client.count_points("devops_rag") == 0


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


def test_qdrant_must_not_filter(memory_qdrant_client: QdrantClient) -> None:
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
        filter_payload={"must_not": {"visibility": "private"}},
        limit=5,
    )
    assert len(res) == 1
    assert res[0]["payload"]["file_path"] == "a.py"


def test_qdrant_set_payload(memory_qdrant_client: QdrantClient) -> None:
    """A write with no filter changes no point. A write with a filter changes the matching points."""
    memory_qdrant_client.ensure_collection("payload_col", vector_size=4)
    p1 = {
        "id": "1",
        "vector": [1.0, 0.0, 0.0, 0.0],
        "payload": {"file_path": "a.py", "visibility": "public"},
    }
    memory_qdrant_client.upsert_points("payload_col", [p1])

    memory_qdrant_client.set_payload("payload_col", {"visibility": "private"}, filter_payload=None)
    unchanged = memory_qdrant_client.scroll_points("payload_col")[0]["payload"]["visibility"]
    memory_qdrant_client.set_payload(
        "payload_col",
        {"visibility": "private"},
        filter_payload={"file_path": "a.py"},
    )
    changed = memory_qdrant_client.scroll_points("payload_col")[0]["payload"]["visibility"]

    assert (unchanged, changed) == ("public", "private")


def test_qdrant_set_payload_of_a_missing_collection_raises_the_typed_error(
    clock: ClockFake,
) -> None:
    """HTTP 404 means that Qdrant does not hold the collection, and a write never reads as done."""
    with serving_qdrant() as served:
        served.error_statuses = [404]
        client = QdrantClient(served.url, timeout=5.0)

        with pytest.raises(QdrantCollectionNotFoundError) as raised:
            client.set_payload("any_col", {"visibility": "public"}, {"file_path": "a.py"})

    assert raised.value.collection == "any_col"


_SET_PAYLOAD_FAILURES = [
    pytest.param(
        400,
        '{"status":{"error":"Bad request: Index required but not found for \\"project_name\\""}}',
        id="400-text-not-found",
    ),
    pytest.param(
        500, '{"status":{"error":"Service internal error: shard 1404 failed"}}', id="500-text-404"
    ),
    pytest.param(500, "", id="500"),
]


@pytest.mark.parametrize(("status", "body"), _SET_PAYLOAD_FAILURES)
def test_qdrant_set_payload_decides_on_the_status_and_not_on_the_words_of_the_answer(
    clock: ClockFake, status: int, body: str
) -> None:
    """An answer with another status than 404 raises `QdrantClientError`, whatever its text says."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, timeout=5.0)
        client.ensure_collection("any_col", 2)
        served.error_statuses = [status]
        served.error_body = body

        with pytest.raises(QdrantClientError, match="Set payload failed") as raised:
            client.set_payload("any_col", {"visibility": "public"}, {"file_path": "a.py"})

    assert not isinstance(raised.value, QdrantCollectionNotFoundError)


def test_qdrant_set_payload_of_the_local_mode_with_no_collection_raises(
    memory_qdrant_client: QdrantClient,
) -> None:
    """A failure that is no HTTP answer raises too: no failed write reads as a write that is done."""
    with pytest.raises(QdrantClientError, match="Set payload failed"):
        memory_qdrant_client.set_payload("none", {"visibility": "public"}, {"file_path": "a.py"})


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


def test_the_real_client_sends_set_payload_and_waits_for_qdrant(clock: ClockFake) -> None:
    """With `wait=true` Qdrant answers after it applies the write, so a failed apply is seen."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, timeout=5.0)
        client.ensure_collection("any_col", 2)
        client.set_payload("any_col", {"visibility": "private"}, {"project_name": "org/a"})
        sent = [path for method, path, _ in served.requests if method == "POST"]

    assert sent == ["/collections/any_col/points/payload?wait=true"]


def _seed_scoped_points(client: QdrantProtocol) -> None:
    """Five points of three projects that differ in visibility, language and document class."""
    client.ensure_collection("scoped", vector_size=4)
    rows = [
        ("pub-a", "org/a", "public", "go", "hand-written"),
        ("priv-a", "org/a", "private", "go", "generated"),
        ("pub-b", "org/b", "public", "python", "generated"),
        ("priv-b", "org/b", "private", "python", "record"),
        ("novis-c", "org/c", None, "go", "tool-owned"),
    ]
    client.upsert_points(
        "scoped",
        [
            {
                "id": name,
                "vector": [1.0, 0.1 * n, 0.0, 0.0],
                "payload": {
                    "file_path": name,
                    "project_name": project,
                    "language": language,
                    "doc_class": doc_class,
                    **({"visibility": visibility} if visibility else {}),
                },
            }
            for n, (name, project, visibility, language, doc_class) in enumerate(rows)
        ],
    )


def _found(client: QdrantProtocol, filter_payload: dict[str, object]) -> set[str]:
    hits = client.search_points(
        "scoped", [1.0, 0.0, 0.0, 0.0], limit=10, filter_payload=filter_payload
    )
    return {hit["payload"]["file_path"] for hit in hits}


def test_a_facet_counts_the_points_of_each_value_of_a_key(contract_client: QdrantProtocol) -> None:
    _seed_scoped_points(contract_client)

    assert contract_client.facet("scoped", "project_name") == {"org/a": 2, "org/b": 2, "org/c": 1}


def test_a_facet_counts_only_the_points_that_match_the_filter(
    contract_client: QdrantProtocol,
) -> None:
    _seed_scoped_points(contract_client)

    counted = contract_client.facet("scoped", "project_name", filter_payload={"language": "go"})

    assert counted == {"org/a": 2, "org/c": 1}


def test_a_facet_stops_at_the_limit(contract_client: QdrantProtocol) -> None:
    _seed_scoped_points(contract_client)

    assert len(contract_client.facet("scoped", "project_name", limit=2)) == 2


def test_a_facet_of_a_missing_collection_is_empty(clock: ClockFake) -> None:
    """Qdrant answers a missing collection with HTTP 404: no value, and no error."""
    with serving_qdrant() as served:
        served.error_statuses = [404]
        client = QdrantClient(served.url, timeout=5.0)

        assert client.facet("missing", "project_name") == {}


def test_a_facet_sends_the_key_the_filter_and_the_limit(clock: ClockFake) -> None:
    with serving_qdrant() as served:
        served.facet_hits = [{"value": "org/a", "count": 7}, {"value": "org/b", "count": 3}]
        client = QdrantClient(served.url, timeout=5.0)

        counted = client.facet(
            "devops_rag", "project_name", filter_payload={"language": "go"}, limit=50
        )

    assert counted == {"org/a": 7, "org/b": 3}
    (method, path, body) = served.bodies[-1]
    assert (method, path) == ("POST", "/collections/devops_rag/facet")
    assert body["key"] == "project_name"
    assert body["limit"] == 50
    assert body["filter"] == {"must": [{"key": "language", "match": {"value": "go"}}]}


def test_a_facet_that_fails_with_another_status_raises(clock: ClockFake) -> None:
    with serving_qdrant() as served:
        served.error_statuses = [400]
        client = QdrantClient(served.url, timeout=5.0)

        with pytest.raises(QdrantClientError, match="Facet failed in 'devops_rag'"):
            client.facet("devops_rag", "project_name")


def test_any_of_keeps_a_point_that_matches_one_of_the_mappings(
    contract_client: QdrantProtocol,
) -> None:
    _seed_scoped_points(contract_client)

    found = _found(
        contract_client, {"any_of": [{"visibility": "public"}, {"project_name": "org/b"}]}
    )

    assert found == {"pub-a", "pub-b", "priv-b"}


def test_any_of_joins_the_other_conditions_by_and(contract_client: QdrantProtocol) -> None:
    _seed_scoped_points(contract_client)

    found = _found(
        contract_client,
        {"any_of": [{"visibility": "public"}, {"project_name": "org/b"}], "language": "python"},
    )

    assert found == {"pub-b", "priv-b"}


def test_any_of_hides_a_point_with_no_visibility_unless_a_mapping_names_its_project(
    contract_client: QdrantProtocol,
) -> None:
    _seed_scoped_points(contract_client)

    assert "novis-c" not in _found(contract_client, {"any_of": [{"visibility": "public"}]})
    assert "novis-c" in _found(
        contract_client, {"any_of": [{"visibility": "public"}, {"project_name": "org/c"}]}
    )


def test_a_mapping_of_any_of_with_two_fields_needs_both(contract_client: QdrantProtocol) -> None:
    _seed_scoped_points(contract_client)

    found = _found(
        contract_client,
        {"any_of": [{"project_name": "org/a", "visibility": "private"}, {"file_path": "pub-b"}]},
    )

    assert found == {"priv-a", "pub-b"}


def test_match_any_keeps_a_point_that_holds_one_of_the_values(
    contract_client: QdrantProtocol,
) -> None:
    _seed_scoped_points(contract_client)

    found = _found(contract_client, {"match_any": {"doc_class": ["hand-written", "record"]}})

    assert found == {"pub-a", "priv-b"}


@pytest.mark.parametrize("key", ["any_of", "match_any"])
def test_a_filter_with_no_alternative_is_refused(contract_client: QdrantProtocol, key: str) -> None:
    """An empty list is no condition for Qdrant, so a filter that held one would let each point in."""
    _seed_scoped_points(contract_client)
    empty: object = [] if key == "any_of" else {"doc_class": []}

    with pytest.raises(ValidationError, match=key):
        _found(contract_client, {key: empty})


@pytest.mark.parametrize(
    "filter_payload",
    [
        {"match_any": {"doc_class": "record"}},
        {"match_any": {"doc_class": 7}},
        {"match_any": {"doc_class": {"record": 1}}},
        {"match_any": ["doc_class"]},
        {"must_not": [{"default_excluded": True}]},
        {"must_not": "default_excluded"},
        {"must_not": None},
        {"any_of": "public"},
        {"any_of": {"visibility": "public"}},
    ],
    ids=[
        "match-any-string",
        "match-any-number",
        "match-any-mapping",
        "match-any-list-of-fields",
        "must-not-list",
        "must-not-string",
        "must-not-none",
        "any-of-string",
        "any-of-mapping",
    ],
)
def test_a_filter_value_of_the_wrong_shape_is_refused(
    contract_client: QdrantProtocol, filter_payload: dict[str, object]
) -> None:
    """A string is no list of values: it would split into characters. A `must_not` that is no
    mapping would drop its exclusion, and a filter with no condition lets each point in."""
    _seed_scoped_points(contract_client)
    keyword = next(iter(filter_payload))

    with pytest.raises(ValidationError, match=keyword):
        _found(contract_client, filter_payload)


def test_a_search_returns_only_the_payload_keys_that_it_names(
    contract_client: QdrantProtocol,
) -> None:
    _seed_scoped_points(contract_client)

    hits = contract_client.search_points(
        "scoped", [1.0, 0.0, 0.0, 0.0], limit=10, with_payload=["file_path", "language"]
    )

    assert {tuple(sorted(hit["payload"])) for hit in hits} == {("file_path", "language")}


def test_a_search_of_a_collection_that_is_not_there_raises_the_typed_error(
    clock: ClockFake,
) -> None:
    with serving_qdrant() as served:
        served.error_statuses = [404]
        client = QdrantClient(served.url, timeout=5.0)

        with pytest.raises(QdrantCollectionNotFoundError) as raised:
            client.search_points("devops_rag", [0.1] * 4, limit=5, query_text="retry")

    assert isinstance(raised.value, QdrantClientError)
    assert raised.value.collection == "devops_rag"
    assert str(raised.value).startswith(
        "Qdrant answered 404 for the collection devops_rag. "
        "The collection does not exist, or the Qdrant address is wrong."
    )


def test_the_error_of_a_missing_collection_names_one_fix_for_each_kind_of_index() -> None:
    """A 404 can come from a wrong address as well, so the text states what is known, and it
    names the command that builds each index and the setting of the address."""
    text = str(QdrantCollectionNotFoundError("devops_libraries"))

    assert [
        "`devops ai rag index`" in text,
        "`devops ai ingest index-libraries`" in text,
        "`qdrant.url`" in text,
    ] == [True, True, True]


def test_a_search_of_a_collection_with_no_point_gives_no_hit(clock: ClockFake) -> None:
    with serving_qdrant(collections=["devops_rag"], points=[]) as served:
        client = QdrantClient(served.url, timeout=5.0)

        assert client.search_points("devops_rag", [0.1] * 4, limit=5, query_text="retry") == []


@pytest.mark.parametrize("status", [400, 401, 403, 500])
def test_the_status_alone_tells_a_missing_collection_from_another_failure(
    clock: ClockFake, status: int
) -> None:
    """An answer whose text says "not found" and "404" is no missing collection with another status."""
    with serving_qdrant() as served:
        served.error_statuses = [status]
        served.error_body = "Not found: Collection `devops_rag` doesn't exist! (404)"
        client = QdrantClient(served.url, timeout=5.0)

        with pytest.raises(QdrantClientError, match="Search failed in 'devops_rag'") as raised:
            client.search_points("devops_rag", [0.1] * 4, limit=5)

    assert not isinstance(raised.value, QdrantCollectionNotFoundError)


def test_a_count_a_scroll_and_a_payload_scroll_of_a_missing_collection_stay_empty(
    clock: ClockFake,
) -> None:
    with serving_qdrant() as served:
        served.error_statuses = [404, 404, 404]
        client = QdrantClient(served.url, timeout=5.0)

        counted = client.count_points("missing")
        scrolled = client.scroll_points("missing")
        payloads = list(client.scroll_payloads("missing", keys=("file_path",), page_size=10))

    assert (counted, scrolled, payloads) == (0, [], [])


def test_the_fake_raises_for_a_collection_that_is_not_there_and_gives_no_hit_for_an_empty_one() -> (
    None
):
    fake = FakeQdrantClient()
    fake.ensure_collection("empty", 4)

    assert fake.search_points("empty", [1.0, 0.0, 0.0, 0.0]) == []
    with pytest.raises(
        QdrantCollectionNotFoundError, match="Qdrant answered 404 for the collection missing"
    ):
        fake.search_points("missing", [1.0, 0.0, 0.0, 0.0])
