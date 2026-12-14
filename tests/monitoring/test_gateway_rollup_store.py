"""Store write tests for the daily gateway failure rollup (#8624)."""

from __future__ import annotations

import json
from datetime import date

import httpx2

from devops_cli.ai.gateway_rollup import run_gateway_rollup
from devops_cli.config.settings import Settings
from devops_cli.http.egress import EgressLevel
from tests.support.fakes.http import WebFake
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.store import InMemoryStoreClient

PROM_URL = "https://prometheus.example.com"
STORE_URL = "https://store.example.com"


def test_rollup_writes_one_json_object_with_four_rows_to_reports_private(
    web: WebFake,
    store_client: InMemoryStoreClient,
    keyring_store: FakeKeyring,
) -> None:
    """Running the rollup records one PutObject in `reports-private` with key `gateway-failures/dt=2026-10-24/rows.json`."""
    keyring_store.values["store_access_key_id"] = "ak"
    keyring_store.values["store_secret_access_key"] = "sk"
    split_series = [
        ({"model_group": "devops-review", "exception_class": "RateLimitError"}, 7.0),
        ({"model_group": "devops-review", "exception_class": "TimeoutError"}, 2.0),
        ({"model_group": "devops-fast", "exception_class": "RateLimitError"}, 4.0),
        ({"model_group": "devops-fast", "exception_class": "TimeoutError"}, 1.0),
    ]

    def handler(request: httpx2.Request) -> httpx2.Response | None:
        if request.url.path != "/api/v1/query":
            return None
        query = request.url.params.get("query", "")
        series = split_series if "sum by" in query else [({}, 14.0)]
        return httpx2.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "resultType": "vector",
                    "result": [
                        {"metric": metric, "value": [1792886400, str(value)]}
                        for metric, value in series
                    ],
                },
            },
        )

    web.serve(handler)

    settings = Settings()
    settings.store.s3_endpoint = STORE_URL
    result = run_gateway_rollup(
        date(2026, 10, 24),
        prometheus_url=PROM_URL,
        prometheus_level=EgressLevel.PUBLIC,
        settings=settings,
    )

    expected_key = "gateway-failures/dt=2026-10-24/rows.json"
    assert result.bucket == "reports-private"
    assert result.key == expected_key

    puts = store_client.calls_for("PutObject")
    assert len(puts) == 1
    assert puts[0].bucket == "reports-private"
    assert puts[0].key == expected_key
    assert puts[0].details["content_type"] == "application/json"

    stored = store_client.objects[("reports-private", expected_key)]
    assert stored.content_type == "application/json"
    body = json.loads(stored.data.decode("utf-8"))
    assert body["day"] == "2026-10-24"
    assert body["rows"] == [
        {
            "day": "2026-10-24",
            "model_group": "devops-fast",
            "error_class": "RateLimitError",
            "n": 4,
        },
        {
            "day": "2026-10-24",
            "model_group": "devops-fast",
            "error_class": "TimeoutError",
            "n": 1,
        },
        {
            "day": "2026-10-24",
            "model_group": "devops-review",
            "error_class": "RateLimitError",
            "n": 7,
        },
        {
            "day": "2026-10-24",
            "model_group": "devops-review",
            "error_class": "TimeoutError",
            "n": 2,
        },
    ]
