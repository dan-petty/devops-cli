"""A Qdrant request gets a retry after a rate-limit or gateway answer, and no retry after another error status."""

from __future__ import annotations

import logging

import pytest

from devops_cli.ai.rag.qdrant import QdrantClient, QdrantClientError
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.qdrant import ServedQdrant, serving_qdrant

pytestmark = pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection")

COLLECTION = "devops_rag"
POINT = {"id": 1, "vector": [1.0, 0.0], "payload": {"file_path": "docs/README.md"}}


def _upsert_requests(served: ServedQdrant) -> list[tuple[str, str]]:
    """The method and the path of each upsert request that the server got."""
    return [
        (method, path.split("?")[0])
        for method, path, _ in served.requests
        if path.split("?")[0].endswith("/points")
    ]


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_a_gateway_or_rate_limit_answer_gets_a_retry(clock: ClockFake, status: int) -> None:
    """The proxy in front of Qdrant answers one upsert with an HTML error page (#6757)."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection(COLLECTION, 2)
        served.error_statuses = [status]

        upserted = client.upsert_points(COLLECTION, [POINT])

    assert (upserted, clock.waits, _upsert_requests(served)) == (
        1,
        [0.5],
        [("PUT", f"/collections/{COLLECTION}/points")] * 2,
    )


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_another_error_status_ends_the_operation_at_once(clock: ClockFake, status: int) -> None:
    """The status alone decides: the word "Timeout" in the body of a refusal gets no retry."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection(COLLECTION, 2)
        served.error_statuses = [status]
        served.error_body = "Timeout error: the operation timed out"

        with pytest.raises(QdrantClientError, match=f"Unexpected Response: {status} "):
            client.upsert_points(COLLECTION, [POINT])

    assert (clock.waits, _upsert_requests(served)) == (
        [],
        [("PUT", f"/collections/{COLLECTION}/points")],
    )


def test_a_retry_logs_at_info_and_a_failed_operation_logs_no_second_record(
    clock: ClockFake, caplog: pytest.LogCaptureFixture
) -> None:
    """A retry is an event, not a warning. The error that the operation raises holds the
    collection and the cause, so no ERROR record repeats it before the raise (#8410)."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection(COLLECTION, 2)
        served.error_statuses = [503, 400]

        with caplog.at_level(logging.DEBUG, logger="devops_cli.ai.rag.qdrant"):
            with pytest.raises(QdrantClientError, match=COLLECTION):
                client.upsert_points(COLLECTION, [POINT])

    assert [(r.levelname, r.getMessage()[:25]) for r in caplog.records] == [
        ("INFO", "Transient error in Qdrant")
    ]


def test_a_429_with_retry_after_waits_that_duration(clock: ClockFake) -> None:
    """A 429 response with Retry-After waits that duration on the clock seam before retrying."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection(COLLECTION, 2)
        served.error_statuses = [429]
        served.retry_after = "4"

        upserted = client.upsert_points(COLLECTION, [POINT])

    assert (upserted, clock.waits, _upsert_requests(served)) == (
        1,
        [4.0],
        [("PUT", f"/collections/{COLLECTION}/points")] * 2,
    )


def test_503_on_every_attempt_raises_qdrant_client_error(clock: ClockFake) -> None:
    """After the final failed attempt, Qdrant raises QdrantClientError without wrapping RetryError."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection(COLLECTION, 2)
        served.error_statuses = [503, 503, 503]

        with pytest.raises(QdrantClientError, match="Unexpected Response: 503") as exc_info:
            client.upsert_points(COLLECTION, [POINT])

    assert "RetryError" not in str(exc_info.value)


@pytest.mark.parametrize("status", [408, 500])
def test_a_shard_timeout_on_every_attempt_raises_after_the_limit(
    clock: ClockFake, status: int
) -> None:
    """Qdrant answers a read that timed out on a shard with 500, and from 1.21 with 408. The
    answer on each attempt ends with the error after `DEFAULT_MAX_RETRIES` attempts (#10580)."""
    with serving_qdrant() as served:
        client = QdrantClient(served.url, api_key="test-key", timeout=5.0)
        client.ensure_collection(COLLECTION, 2)
        served.error_statuses = [status] * 5

        with pytest.raises(QdrantClientError, match=f"Unexpected Response: {status} "):
            client.upsert_points(COLLECTION, [POINT])

    assert len(_upsert_requests(served)) == 3
