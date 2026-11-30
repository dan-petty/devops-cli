"""App webhook failed delivery redelivery via GitHubSession.rest and App JWT (#4560)."""

from __future__ import annotations

import json
import time
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import jwt as pyjwt
import pytest

from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_ROADMAP_REDELIVER_LEDGER_FILENAME,
    CONST_SERVICE_METRIC_WEBHOOK_UNRESOLVED_DELIVERIES,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_MAX_RETRIES,
    DEFAULT_GH_SECONDARY_RATE_WAIT,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
)
from devops_cli.exceptions import GitHubRateLimitError
from devops_cli.github.app_installation import configured_app
from devops_cli.github.hook_redelivery import redeliver_failed_deliveries
from devops_cli.github.rate_limiter import identity_rate_limiter, set_request_gate
from devops_cli.github.request_scope import request_scope
from devops_cli.github.session import GitHubSession, reset_github_session
from devops_cli.roadmap.run import identity_refused
from devops_cli.server.service import RequestBudget
from devops_cli.telemetry.instruments import GITHUB_REQUESTS_TOTAL
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store")


class _RedeliverFake:
    """Faked App webhook deliveries and attempts server for /app/hook/deliveries."""

    def __init__(self) -> None:
        self.deliveries: list[dict[str, Any]] = []
        self.list_response: httpx2.Response | None = None
        self.attempt_response: httpx2.Response | None = None
        self.requests: list[tuple[str, str, str]] = []
        self.attempt_ids: list[int] = []

    def seed(self, *entries: tuple[int, str, float, int]) -> None:
        """Seed `(id, guid, minutes_ago, status_code)` entries, newest first."""
        self.deliveries = [
            {
                "id": did,
                "guid": guid,
                "delivered_at": (NOW - timedelta(minutes=mins))
                .isoformat(timespec="milliseconds")
                .replace("+00:00", "Z"),
                "status_code": code,
            }
            for did, guid, mins, code in entries
        ]

    def answer(self, request: httpx2.Request) -> httpx2.Response | None:
        path = request.url.path
        if not path.startswith("/app/hook/deliveries"):
            return None
        full = f"{path}?{request.url.query.decode()}" if request.url.query else path
        auth = request.headers.get("authorization", "")
        self.requests.append((request.method, full, auth))
        if request.method == "GET" and path == "/app/hook/deliveries":
            if self.list_response is not None:
                return self.list_response
            qs = {k: v[0] for k, v in parse_qs(urlsplit(full).query).items()}
            size = int(qs.get("per_page", str(DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE)))
            return httpx2.Response(200, json=self.deliveries[:size])
        if request.method == "POST" and path.endswith("/attempts"):
            did = int(path.split("/")[-2])
            self.attempt_ids.append(did)
            return self.attempt_response or httpx2.Response(202, json={"status": "accepted"})
        return github_json({"message": "Not Found"}, status=404)


@pytest.fixture
def redeliver_api(
    onboard_app_key: str,
    config: Any,
    monkeypatch: pytest.MonkeyPatch,
    github_api: GitHubApiFake,
) -> _RedeliverFake:
    reset_github_session()
    GLOBAL_METRICS.clear_metric(CONST_SERVICE_METRIC_WEBHOOK_UNRESOLVED_DELIVERIES)
    config(
        service={"github_app": {"app_id": 1001, "installation_id": 42, "slug": "devops-roadmap"}}
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, onboard_app_key)
    identity_rate_limiter(configured_app().ledger_key).update_quota(
        "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    fake = _RedeliverFake()
    github_api.serve(fake.answer)
    return fake


def _unresolved_gauge() -> float:
    return GLOBAL_METRICS.get_gauge_value(CONST_SERVICE_METRIC_WEBHOOK_UNRESOLVED_DELIVERIES)


def test_redeliver_selects_failed_guid_uses_app_jwt_and_skips_delivered_guid(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """Failed guid gets one attempts POST with App JWT Bearer header; delivered guid gets none."""
    redeliver_api.seed(
        (202, "guid-ok", 2.0, 202),
        (201, "guid-fail", 3.0, 502),
    )
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert redeliver_api.attempt_ids == [201]
    assert _unresolved_gauge() == 1.0
    assert all(auth.startswith("Bearer ") for _, _, auth in redeliver_api.requests)
    token = redeliver_api.requests[0][2].removeprefix("Bearer ")
    claims = pyjwt.decode(token, options={"verify_signature": False})
    assert int(claims["iss"]) == 1001
    saved = json.loads(ledger.read_text(encoding="utf-8"))
    assert list(saved["pending"]) == ["guid-fail"]


def test_later_2xx_attempt_clears_guid_from_redeliver_json(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """A guid with a later 2xx attempt sends no attempts request and leaves pending empty."""
    redeliver_api.seed(
        (202, "guid-healed", 1.0, 202),
        (201, "guid-healed", 5.0, 502),
    )
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert redeliver_api.attempt_ids == []
    assert _unresolved_gauge() == 0.0
    saved = json.loads(ledger.read_text(encoding="utf-8"))
    assert saved["pending"] == {}


def test_pending_guid_survives_cursor_advance_and_retries_newest_failed_id(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """Pending guid survives cursor advances, retries newest failed id, then clears on 2xx."""
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    redeliver_api.seed((101, "guid-flaky", 10.0, 502))
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW - timedelta(minutes=8))
    assert redeliver_api.attempt_ids == [101]

    # Cursor advances past 101 to 103; newest failed attempt of guid-flaky is 102.
    redeliver_api.attempt_ids.clear()
    redeliver_api.seed(
        (103, "guid-other", 1.0, 200),
        (102, "guid-flaky", 2.0, 503),
        (101, "guid-flaky", 10.0, 502),
    )
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    assert redeliver_api.attempt_ids == [102]
    assert _unresolved_gauge() == 1.0
    saved = json.loads(ledger.read_text(encoding="utf-8"))
    assert (saved["cursor"], saved["pending"]["guid-flaky"]["id"]) == (103, 102)

    # Next run sees 2xx for guid-flaky -> clears pending & gauge resets to 0.
    redeliver_api.attempt_ids.clear()
    redeliver_api.seed((104, "guid-flaky", -1.0, 202), (103, "guid-other", 1.0, 200))
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=5))
    assert redeliver_api.attempt_ids == []
    assert _unresolved_gauge() == 0.0
    assert json.loads(ledger.read_text(encoding="utf-8"))["pending"] == {}


def test_deliveries_older_than_3_days_are_skipped_and_dropped(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """Deliveries older than 3 days before now receive no attempt and drop from redeliver.json."""
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    redeliver_api.seed((101, "guid-old", 4 * 24 * 60.0, 500))

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert redeliver_api.attempt_ids == []
    assert _unresolved_gauge() == 0.0
    assert json.loads(ledger.read_text(encoding="utf-8"))["pending"] == {}


def test_no_app_webhook_404_or_empty_exits_cleanly_with_zero_gauge(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """HTTP 404 or empty list from /app/hook/deliveries sends no attempts and sets gauge to 0."""
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    redeliver_api.list_response = github_json({"message": "Not Found"}, status=404)

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert (redeliver_api.attempt_ids, _unresolved_gauge()) == ([], 0.0)

    redeliver_api.list_response = None
    redeliver_api.seed()
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    assert (redeliver_api.attempt_ids, _unresolved_gauge()) == ([], 0.0)


def test_a_rate_limited_attempt_waits_ends_the_round_and_refuses_no_identity(
    redeliver_api: _RedeliverFake,
    github_api: GitHubApiFake,
    tmp_path: Path,
) -> None:
    """GitHub rate-limits an attempts POST with a 403 that carries no rate-limit header. The row
    waits before each resend, sends no attempt for the next guid, keeps both guids pending, and
    raises no refused identity, so the Service does not halt (#7911)."""
    redeliver_api.seed((302, "guid-b", 2.0, 502), (301, "guid-a", 3.0, 502))
    redeliver_api.attempt_response = github_json(
        {"message": "API rate limit exceeded for integration ID 1001."}, status=403
    )
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    with pytest.raises(GitHubRateLimitError) as raised:
        redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert not identity_refused(raised.value)
    assert redeliver_api.attempt_ids == [301] * (DEFAULT_GH_MAX_RETRIES + 1)
    assert len(github_api.waits) == DEFAULT_GH_MAX_RETRIES
    assert min(github_api.waits) >= DEFAULT_GH_SECONDARY_RATE_WAIT
    saved = json.loads(ledger.read_text(encoding="utf-8"))
    assert sorted(saved["pending"]) == ["guid-a", "guid-b"]


def test_request_budget_and_github_metrics_count_three_attempts_under_redeliver_row(
    redeliver_api: _RedeliverFake,
    otlp: FakeCollector,
    tmp_path: Path,
) -> None:
    """One list request and two attempts admit 3 budget slots and count 3 under row='redeliver'."""
    otlp.clear()
    redeliver_api.seed(
        (301, "guid-a", 2.0, 502),
        (302, "guid-b", 3.0, 503),
    )
    app = configured_app()
    assert app is not None
    # Use a non-renews session identity to confirm token= uses the App JWT without installation minting.
    from devops_cli.core.process import GitHubIdentity

    session = GitHubSession(GitHubIdentity(key=app.ledger_key, login=app.bot_login, renews=False))
    budget = RequestBudget(clock=lambda: NOW, limit=100)
    admitted = 0

    def counting_admit() -> None:
        nonlocal admitted
        budget.admit()
        admitted += 1

    set_request_gate(counting_admit, budget.refund)
    try:
        with request_scope(repo=REPO, row="redeliver"):
            redeliver_failed_deliveries(
                ledger_path=tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME,
                now=NOW,
                session=session,
            )
    finally:
        set_request_gate(None)
        session.close()

    assert (admitted, budget.spent(), redeliver_api.attempt_ids) == (3, 3, [301, 302])
    points = [
        (labels.get("method"), int(value))
        for labels, value in otlp.points(GITHUB_REQUESTS_TOTAL.name)
        if labels.get("row") == "redeliver" and labels.get("repo") == REPO
    ]
    assert sorted(points) == [("GET", 1), ("POST", 2)]
