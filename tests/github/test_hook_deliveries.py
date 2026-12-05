"""App webhook failed delivery reporting via GET /app/hook/deliveries (#4417)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES,
)
from devops_cli.config.defaults import (
    DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
)
from devops_cli.exceptions import GitHubOperationError
from devops_cli.github.hook_deliveries import report_delivery_failures, reset_set_codes
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.github import API, GitHubApiFake, github_json
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store")

OTHER_REPO = "example-org/other"


@pytest.fixture(autouse=True)
def _clean_state(
    onboard_app_key: str,
    config: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reset delivery gauges/cursors and configure the Service GitHub App for App JWT reads."""
    GLOBAL_METRICS.clear_metric(CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES)
    reset_set_codes()
    config(
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"example": 42},
                "slug": "devops-roadmap",
            }
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, onboard_app_key)


class _AppHookDeliveriesFake:
    """Minimal App webhook deliveries server backing /app/hook/deliveries endpoints."""

    def __init__(self) -> None:
        self.items: list[tuple[dict[str, Any], str | None]] = []
        self.list_override: list[httpx2.Response] = []
        self.next_link_override: str | None = None
        self.requested: list[str] = []

    def seed(self, *deliveries: tuple[int, float, int, str | None]) -> None:
        """Seed `(delivery_id, minutes_ago, status_code, repo_full_name)` entries, newest first."""
        self.items = [
            (
                {
                    "id": did,
                    "delivered_at": (NOW - timedelta(minutes=mins))
                    .isoformat(timespec="milliseconds")
                    .replace("+00:00", "Z"),
                    "status_code": code,
                },
                repo,
            )
            for did, mins, code, repo in deliveries
        ]

    def answer(self, request: httpx2.Request) -> httpx2.Response | None:
        path = request.url.path
        if not path.startswith("/app/hook/deliveries"):
            return None
        full = f"{path}?{request.url.query.decode()}" if request.url.query else path
        self.requested.append(full)
        if path == "/app/hook/deliveries":
            if self.list_override:
                return self.list_override.pop(0)
            qs = {k: v[0] for k, v in parse_qs(urlsplit(full).query).items()}
            size = int(qs.get("per_page", str(DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE)))
            start = int(qs.get("cursor", "v1_0").removeprefix("v1_"))
            page = [item for item, _ in self.items[start : start + size]]
            headers: dict[str, str] = {}
            if self.next_link_override is not None:
                headers["Link"] = f'<{self.next_link_override}>; rel="next"'
            elif start + size < len(self.items):
                nxt = f"{API}/app/hook/deliveries?per_page={size}&cursor=v1_{start + size}"
                headers["Link"] = f'<{nxt}>; rel="next"'
            return httpx2.Response(200, json=page, headers=headers)
        did = int(path.rsplit("/", 1)[-1])
        for item, repo in self.items:
            if item["id"] == did:
                payload = {"repository": {"full_name": repo}} if repo is not None else {}
                return github_json({"id": did, "request": {"payload": payload}})
        return github_json({"message": "Not Found"}, status=404)


@pytest.fixture
def app_deliveries(github_api: GitHubApiFake) -> _AppHookDeliveriesFake:
    fake = _AppHookDeliveriesFake()
    github_api.serve(fake.answer)
    return fake


def _failures(code: str) -> float:
    return GLOBAL_METRICS.get_gauge_value(
        CONST_SERVICE_METRIC_WEBHOOK_DELIVERY_FAILURES, labels={"repo": REPO, "code": code}
    )


def test_app_deliveries_filter_to_repository_and_ignore_repository_routes(
    app_deliveries: _AppHookDeliveriesFake,
    github_api: GitHubApiFake,
) -> None:
    """Reads GET /app/hook/deliveries and per-delivery details only, counting failures for REPO."""
    app_deliveries.seed(
        (1, 1, 403, REPO),
        (2, 2, 202, REPO),
        (3, 3, 502, OTHER_REPO),
        (4, 4, 403, REPO),
        (5, 5, 500, None),
        (6, 20, 403, REPO),
    )

    failed = report_delivery_failures(REPO, NOW)

    assert dict(failed) == {"403": 2}
    assert _failures("403") == 2.0
    assert _failures("202") == 0.0
    assert _failures("502") == 0.0
    assert not any("/hooks" in url for url in github_api.requested)
    assert (
        f"/app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
        in app_deliveries.requested
    )
    assert "/app/hook/deliveries/2" not in app_deliveries.requested


def test_a_code_that_the_next_read_does_not_find_is_set_to_0(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """Cleared failure codes reset their gauge series to 0 on the next good read."""
    app_deliveries.seed((1, 1, 403, REPO), (2, 2, 403, REPO))
    report_delivery_failures(REPO, NOW)
    before = _failures("403")

    app_deliveries.seed((3, -12, 202, REPO), (4, 3, 202, REPO))
    failed = report_delivery_failures(REPO, NOW + timedelta(minutes=13))

    assert (before, dict(failed), _failures("403")) == (2.0, {}, 0.0)


def test_a_read_counts_across_pages_since_last_good_read(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """Pagination follows rel=next links until a delivery precedes the last good read."""
    burst = [(1000 + i, i / 10, 403, REPO) for i in range(100)]
    older = [(2001, 22, 502, REPO), (2002, 29, 403, REPO), (2003, 31, 403, REPO)]
    app_deliveries.seed(*burst, (1999, 21, 202, REPO), *older)
    app_deliveries.list_override = [github_json([])]
    report_delivery_failures(REPO, NOW - timedelta(minutes=30))

    failed = report_delivery_failures(REPO, NOW)

    assert dict(failed) == {"403": 101, "502": 1}
    assert any("cursor=v1_100" in req for req in app_deliveries.requested)


def test_a_failed_read_keeps_last_good_timestamp_and_untrusted_origin_raises(
    app_deliveries: _AppHookDeliveriesFake,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Failed reads keep the previous window start, cap pages, and reject non-GitHub Link origins."""
    app_deliveries.seed((1, 1, 202, REPO), (2, 25, 403, REPO), (3, 45, 403, REPO))
    app_deliveries.list_override = [
        github_json([]),
        github_json({"message": "Forbidden"}, status=403),
    ]
    report_delivery_failures(REPO, NOW - timedelta(minutes=40))
    with pytest.raises(GitHubOperationError, match=r"403|Forbidden"):
        report_delivery_failures(REPO, NOW - timedelta(minutes=20))

    failed = report_delivery_failures(REPO, NOW)
    assert dict(failed) == {"403": 1}

    reset_set_codes()
    app_deliveries.seed((10, 1, 403, REPO))
    app_deliveries.next_link_override = "https://example.com/app/hook/deliveries?cursor=v1_1"
    with pytest.raises(GitHubOperationError, match="another origin"):
        report_delivery_failures(REPO, NOW)

    app_deliveries.next_link_override = None
    pages = DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES
    size = DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE
    app_deliveries.seed(*[(100 + i, 1 + i / 100, 202, REPO) for i in range(size * (pages + 1))])
    with caplog.at_level(logging.WARNING):
        report_delivery_failures(REPO, NOW)
    assert any(f"stopped after {pages} pages" in rec.getMessage() for rec in caplog.records)
