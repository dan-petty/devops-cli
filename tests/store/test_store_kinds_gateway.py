"""Store content-kind tests for daily gateway failure rollups (#8624)."""

from __future__ import annotations

import json

from devops_cli.config.settings import Settings
from devops_cli.store.kinds import resolve_content_kind
from devops_cli.store.ops import list_kind_objects
from tests.support.fakes.keyring import FakeKeyring
from tests.support.fakes.store import InMemoryStoreClient


def test_gateway_failures_kind_lists_seeded_day_object(
    store_client: InMemoryStoreClient,
    keyring_store: FakeKeyring,
) -> None:
    """Seeding `reports-private/gateway-failures/dt=2026-10-24/rows.json` lists under `gateway-failures`."""
    keyring_store.values["store_access_key_id"] = "ak"
    keyring_store.values["store_secret_access_key"] = "sk"
    spec = resolve_content_kind("gateway-failures")
    assert spec.bucket == "reports-private"
    assert spec.prefix == "gateway-failures/"
    assert spec.visibility == "private"

    key = "gateway-failures/dt=2026-10-24/rows.json"
    store_client.seed(
        "reports-private",
        key,
        json.dumps({"day": "2026-10-24", "rows": []}).encode("utf-8"),
        content_type="application/json",
    )

    settings = Settings()
    settings.store.s3_endpoint = "https://store.example.com"
    listed = list_kind_objects("gateway-failures", settings=settings)

    assert [item.key for item in listed] == [key]
    assert listed[0].key.endswith("dt=2026-10-24/rows.json")
