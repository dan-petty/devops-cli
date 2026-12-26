"""App webhook failed delivery redelivery via GitHubSession.rest and App JWT (#4560)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import jwt as pyjwt
import pytest
from fakeredis import FakeServer

from devops_cli.config.constants import (
    CONST_GITHUB_APP_PRIVATE_KEY_ENV,
    CONST_ROADMAP_REDELIVER_LEDGER_FILENAME,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_MAX_RETRIES,
    DEFAULT_GH_SECONDARY_RATE_WAIT,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
)
from devops_cli.exceptions import GitHubOperationError, GitHubRateLimitError
from devops_cli.github.app_installation import configured_app
from devops_cli.github.hook_redelivery import redeliver_failed_deliveries
from devops_cli.github.rate_limiter import identity_rate_limiter, set_request_gate
from devops_cli.github.request_scope import request_scope
from devops_cli.github.session import GitHubSession, reset_github_session
from devops_cli.roadmap.run import identity_refused
from devops_cli.roadmap.shared_state import RequestLimits, RequestWindows
from devops_cli.telemetry.instruments import GITHUB_REQUESTS_TOTAL
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import API, GitHubApiFake, github_json, next_page
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.fakes.valkey import valkey_client_on
from tests.support.roadmap_run import NOW, POLL_KEY, REPO

pytestmark = pytest.mark.usefixtures("keyring_store")


class _RedeliverFake:
    """Faked App webhook deliveries and attempts server for /app/hook/deliveries."""

    # Answers a request in place of the fake, when a test sets it and it returns a response.
    refusal: Callable[[httpx2.Request], httpx2.Response | None] | None = None

    def __init__(self, collector: FakeCollector) -> None:
        self._collector = collector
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

    def unresolved(self) -> float:
        """The last value of the gauge that the row sent over OTLP."""
        return self._collector.points("devops_cli_service_webhook_unresolved_deliveries")[-1][1]

    def answer(self, request: httpx2.Request) -> httpx2.Response | None:
        path = request.url.path
        if not path.startswith("/app/hook/deliveries"):
            return None
        full = f"{path}?{request.url.query.decode()}" if request.url.query else path
        auth = request.headers.get("authorization", "")
        self.requests.append((request.method, full, auth))
        refused = self.refusal(request) if self.refusal else None
        if refused is not None:
            return refused
        if request.method == "GET" and path == "/app/hook/deliveries":
            if self.list_response is not None:
                return self.list_response
            qs = {k: v[0] for k, v in parse_qs(urlsplit(full).query).items()}
            size = int(qs.get("per_page", str(DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE)))
            number = int(qs.get("page", "1"))
            page = self.deliveries[(number - 1) * size : number * size]
            more = len(self.deliveries) > number * size
            link = next_page(f"{path}?per_page={size}&page={number + 1}") if more else {}
            return httpx2.Response(200, json=page, headers=link)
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
    otlp: FakeCollector,
) -> _RedeliverFake:
    reset_github_session()
    config(
        service={
            "github_app": {
                "app_id": 1001,
                "installation_ids": {"example-org": 42},
                "slug": "devops-roadmap",
            }
        }
    )
    monkeypatch.setenv(CONST_GITHUB_APP_PRIVATE_KEY_ENV, onboard_app_key)
    identity_rate_limiter(configured_app().ledger_key).update_quota(
        "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    fake = _RedeliverFake(otlp)
    github_api.serve(fake.answer)
    return fake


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
    assert redeliver_api.unresolved() == 1.0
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
    assert redeliver_api.unresolved() == 0.0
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
    assert redeliver_api.unresolved() == 1.0
    saved = json.loads(ledger.read_text(encoding="utf-8"))
    assert (saved["cursor"], saved["pending"]["guid-flaky"]["id"]) == (103, 102)

    # Next run sees 2xx for guid-flaky -> clears pending & gauge resets to 0.
    redeliver_api.attempt_ids.clear()
    redeliver_api.seed((104, "guid-flaky", -1.0, 202), (103, "guid-other", 1.0, 200))
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=5))
    assert redeliver_api.attempt_ids == []
    assert redeliver_api.unresolved() == 0.0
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
    assert redeliver_api.unresolved() == 0.0
    assert json.loads(ledger.read_text(encoding="utf-8"))["pending"] == {}


def test_no_app_webhook_404_or_empty_exits_cleanly_with_zero_gauge(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """HTTP 404 or empty list from /app/hook/deliveries sends no attempts and sets gauge to 0."""
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    redeliver_api.list_response = github_json({"message": "Not Found"}, status=404)

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert (redeliver_api.attempt_ids, redeliver_api.unresolved()) == ([], 0.0)

    redeliver_api.list_response = None
    redeliver_api.seed()
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    assert (redeliver_api.attempt_ids, redeliver_api.unresolved()) == ([], 0.0)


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
    server = FakeServer(server_type="valkey")
    windows = RequestWindows(
        valkey_client_on(server),
        "42",
        RequestLimits(per_hour=100, content_per_minute=60, content_per_hour=400),
    )
    admitted = 0

    def counting_admit(*, content: bool = False, resource: str = "core") -> None:
        nonlocal admitted
        windows.admit(content=content, resource=resource)
        admitted += 1

    set_request_gate(counting_admit)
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

    assert (admitted, windows.spent(), redeliver_api.attempt_ids) == (3, 3, [301, 302])
    points = [
        (labels.get("method"), int(value))
        for labels, value in otlp.points(GITHUB_REQUESTS_TOTAL.name)
        if labels.get("row") == "redeliver" and labels.get("repo") == REPO
    ]
    assert sorted(points) == [("GET", 1), ("POST", 2)]


def _claims(request: httpx2.Request) -> dict[str, Any]:
    token = request.headers["authorization"].removeprefix("Bearer ")
    return dict(pyjwt.decode(token, options={"verify_signature": False}))


def test_the_row_asks_once_for_the_app_from_the_first_repository_of_the_service(
    redeliver_api: _RedeliverFake,
    config: Any,
    roadmap_store: InMemoryRoadmapStore,
    tmp_path: Path,
) -> None:
    """The App owns the deliveries, so a round of each repository sends one attempt for each
    delivery in total. The first repository of `service.repos` keeps the ledger at the path it
    had, so a ledger of an earlier release carries its cursor and pending guids over (#7925)."""
    from devops_cli.roadmap.run import NO_MODEL_ROWS, run_due_jobs

    second = "example/second"
    config(service={"repos": [REPO, second]})
    ledger = tmp_path / "roadmap" / REPO / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    ledger.parent.mkdir(parents=True)
    kept = {"id": 90, "delivered_at": (NOW - timedelta(hours=1)).isoformat(), "status_code": 502}
    ledger.write_text(json.dumps({"cursor": 100, "pending": {"guid-kept": kept}}), "utf-8")
    redeliver_api.seed((101, "guid-new", 2.0, 502), (100, "guid-seen", 3.0, 200))
    table = tuple(row for row in NO_MODEL_ROWS if row.name == "redeliver")

    for repo in (second, REPO):
        run_due_jobs(
            repo, roadmap_store, batch={POLL_KEY: 1}, table=table, data_dir=tmp_path, now=NOW
        )

    assert (
        redeliver_api.attempt_ids,
        redeliver_api.unresolved(),
        sorted(tmp_path.rglob(CONST_ROADMAP_REDELIVER_LEDGER_FILENAME)),
    ) == ([90, 101], 2.0, [ledger])


def test_each_attempt_and_resend_carries_a_jwt_that_is_valid_when_it_is_sent(
    redeliver_api: _RedeliverFake,
    clock: ClockFake,
    tmp_path: Path,
) -> None:
    """A round lasts longer than one App JWT: each answer takes a minute, and one resend waits
    more than 10 minutes. GitHub accepts every attempt (#7925)."""
    redeliver_api.seed(*((did, f"guid-{did}", 2.0, 502) for did in range(412, 400, -1)))
    ledger_key = configured_app().ledger_key
    limited: list[int] = []

    def pass_time(minutes: int) -> None:
        clock.shift(timedelta(minutes=minutes))
        # The Service's other requests keep the quota of the identity fresh.
        identity_rate_limiter(ledger_key).update_quota(
            "core", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
        )

    def slow_github(request: httpx2.Request) -> httpx2.Response | None:
        if _claims(request)["exp"] <= time.time():
            return github_json({"message": "Bad credentials"}, status=401)
        if request.url.path.endswith("/405/attempts") and not limited:
            limited.append(405)
            pass_time(11)
            return httpx2.Response(429, headers={"retry-after": "1"}, json={})
        pass_time(1)
        return None

    redeliver_api.refusal = slow_github

    redeliver_failed_deliveries(ledger_path=tmp_path / "redeliver.json", now=NOW)

    assert (limited, redeliver_api.attempt_ids) == ([405], list(range(401, 413)))


def test_a_refused_attempt_does_not_end_the_others_and_stays_pending(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """GitHub refuses one delivery. The round asks for each other one, keeps every guid pending,
    and then fails with the refusal, which is no refused identity (#7925)."""
    from devops_cli.exceptions import GitHubOperationError
    from devops_cli.roadmap.run import identity_refused

    redeliver_api.seed(*((did, f"guid-{did}", 2.0, 502) for did in (503, 502, 501)))
    redeliver_api.refusal = lambda request: (
        github_json({"message": "Validation Failed"}, status=422)
        if request.url.path.endswith("/501/attempts")
        else None
    )
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    with pytest.raises(GitHubOperationError) as raised:
        redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert (
        raised.value.details.get("status"),
        identity_refused(raised.value),
        redeliver_api.attempt_ids,
        sorted(json.loads(ledger.read_text(encoding="utf-8"))["pending"]),
    ) == (422, False, [502, 503], ["guid-501", "guid-502", "guid-503"])


@pytest.mark.parametrize(
    ("status", "raised"), [(401, "GitHubUnauthenticatedError"), (429, "GitHubRateLimitError")]
)
def test_a_refused_identity_or_a_rate_limit_ends_the_round(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
    status: int,
    raised: str,
) -> None:
    """A 401 refuses the App and a rate limit holds it, so no later delivery gets an attempt
    (#2161, #7925)."""
    from devops_cli.exceptions import GitHubOperationError

    redeliver_api.seed((602, "guid-b", 2.0, 502), (601, "guid-a", 3.0, 502))
    redeliver_api.refusal = lambda request: (
        httpx2.Response(status, headers={"retry-after": "1"}, json={})
        if request.method == "POST"
        else None
    )

    with pytest.raises(GitHubOperationError) as caught:
        redeliver_failed_deliveries(ledger_path=tmp_path / "redeliver.json", now=NOW)

    asked = {path for method, path, _ in redeliver_api.requests if method == "POST"}
    assert (type(caught.value).__name__, asked) == (raised, {"/app/hook/deliveries/601/attempts"})


def _failed_entries(first: int, last: int) -> list[tuple[int, str, float, int]]:
    """Failed deliveries with the ids `first` to `last`, newest first."""
    return [(did, f"guid-{did}", 2.0, 502) for did in range(last, first - 1, -1)]


def _saved_pending(ledger: Path) -> dict[str, Any]:
    pending: dict[str, Any] = json.loads(ledger.read_text(encoding="utf-8"))["pending"]
    return pending


def test_a_round_sends_at_most_40_attempts_and_leaves_the_rest_unattempted(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """100 pending guids and a GitHub that accepts each attempt give 40 POSTs, and 60 guids keep
    no `last_attempt_at` (#7920)."""
    redeliver_api.seed(*_failed_entries(101, 200))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    pending = _saved_pending(ledger)
    assert (
        redeliver_api.attempt_ids,
        len(pending),
        sum(1 for entry in pending.values() if entry["last_attempt_at"] is not None),
        sum(1 for entry in pending.values() if entry["last_attempt_at"] is None),
    ) == (list(range(101, 141)), 100, 40, 60)


def test_an_accepted_attempt_gets_no_second_attempt_while_no_newer_entry_is_listed(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """A guid accepted in one round gets no POST in the next round, and the ledger keeps the
    accepted record (#7920)."""
    redeliver_api.seed((101, "guid-a", 5.0, 502))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    assert (redeliver_api.attempt_ids, _saved_pending(ledger)["guid-a"]["accepted"]) == (
        [101],
        True,
    )


def test_a_newer_failed_entry_clears_the_accepted_record_and_gets_one_attempt(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """GitHub lists a newer failed delivery of an accepted guid: the record clears and the round
    sends one POST for the newer delivery (#7920)."""
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    redeliver_api.seed((101, "guid-a", 10.0, 502))
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    redeliver_api.attempt_ids.clear()
    redeliver_api.attempt_response = httpx2.Response(500, json={})
    redeliver_api.seed((102, "guid-a", 5.0, 502), (101, "guid-a", 10.0, 502))

    with pytest.raises(GitHubOperationError) as raised:
        redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    entry = _saved_pending(ledger)["guid-a"]
    assert (
        raised.value.details.get("status"),
        redeliver_api.attempt_ids,
        entry["id"],
        entry["accepted"],
    ) == (500, [102], 102, False)


def test_a_rate_limit_on_the_40th_attempt_keeps_39_accepted_records(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """The ledger is saved after each accepted POST, so a rate limit later in the round does not
    repeat those attempts in the next round (#7920)."""
    redeliver_api.seed(*_failed_entries(201, 245))
    redeliver_api.refusal = lambda request: (
        httpx2.Response(429, headers={"retry-after": "1"}, json={})
        if request.method == "POST" and len(redeliver_api.attempt_ids) >= 39
        else None
    )
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    with pytest.raises(GitHubRateLimitError) as raised:
        redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    accepted = [guid for guid, entry in _saved_pending(ledger).items() if entry["accepted"]]
    assert (type(raised.value).__name__, len(accepted), redeliver_api.attempt_ids) == (
        "GitHubRateLimitError",
        39,
        list(range(201, 240)),
    )

    redeliver_api.refusal = None
    redeliver_api.attempt_ids.clear()
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    assert redeliver_api.attempt_ids == list(range(240, 246))


def test_the_cap_rotates_over_the_pending_set_by_last_attempt_then_delivery_id(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """60 guids attempted an hour ago and 40 guids attempted two hours ago: the round sends the
    40 older ones, the oldest delivery ID first (#7920)."""
    redeliver_api.seed()
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    def entry(did: int, attempted: timedelta) -> dict[str, Any]:
        return {
            "id": did,
            "delivered_at": (NOW - timedelta(hours=3)).isoformat(),
            "status_code": 502,
            "last_attempt_at": (NOW - attempted).isoformat(),
            "accepted": False,
        }

    pending = {f"guid-{did}": entry(did, timedelta(hours=1)) for did in range(1, 61)}
    pending |= {f"guid-{did}": entry(did, timedelta(hours=2)) for did in range(101, 141)}
    ledger.write_text(json.dumps({"cursor": 500, "pending": pending}), "utf-8")

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert redeliver_api.attempt_ids == list(range(101, 141))


def test_a_second_round_on_the_same_ledger_file_sends_no_attempt_for_an_accepted_guid(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """One round for each App: the second round reads the ledger file that the first one saved
    and sends nothing for the guid that GitHub accepted, so the ledger keeps one pending guid
    (#7920)."""
    redeliver_api.seed((301, "guid-a", 4.0, 502), (300, "guid-b", 6.0, 200))
    ledger = tmp_path / "roadmap" / REPO / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    first = redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    second = redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    assert (first, second, redeliver_api.attempt_ids, list(_saved_pending(ledger))) == (
        1,
        1,
        [301],
        ["guid-a"],
    )


_PAGE_SIZE = DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE


def _list_requests(redeliver_api: _RedeliverFake) -> list[str]:
    """The paths with the query of each GET of the delivery list, in the order they were sent."""
    return [path for method, path, _ in redeliver_api.requests if method == "GET"]


def _write_cursor(ledger: Path, cursor: int, **more: Any) -> None:
    ledger.write_text(json.dumps({"cursor": cursor, "pending": {}, **more}), "utf-8")


def _saved(ledger: Path) -> dict[str, Any]:
    saved: dict[str, Any] = json.loads(ledger.read_text(encoding="utf-8"))
    return saved


def test_a_backlog_past_the_page_cap_stores_the_page_cursor_and_keeps_the_delivery_cursor(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """1,300 newer deliveries span 13 pages: the round reads 12, stores the cursor of page 13,
    and leaves the delivery cursor at 1000 (#7920)."""
    redeliver_api.seed(*_failed_entries(1001, 2300))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    _write_cursor(ledger, 1000)

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    saved = _saved(ledger)
    assert (len(_list_requests(redeliver_api)), saved["cursor"], saved["scan_newest"]) == (
        12,
        1000,
        2300,
    )
    assert saved["page_cursor"].endswith("page=13")


def test_a_backlog_read_to_the_cursor_records_every_delivery_and_clears_the_page_cursor(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """1,000 newer deliveries fill 10 pages and page 11 holds delivery 1000: 11 GETs, every
    delivery pending, the delivery cursor at the newest id and no page cursor (#7920)."""
    redeliver_api.seed(*_failed_entries(1000, 2000))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    _write_cursor(ledger, 1000)

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    saved = _saved(ledger)
    assert (
        len(_list_requests(redeliver_api)),
        len(saved["pending"]),
        saved["cursor"],
        saved["page_cursor"],
    ) == (11, 1000, 2000, None)
    assert redeliver_api.unresolved() == 1000.0


def test_a_success_on_an_older_page_does_not_clear_a_newer_failure_of_the_same_guid(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """The failure of a guid on page 1 stays pending against its older success on page 2."""
    redeliver_api.seed(
        (500, "guid-x", 1.0, 502),
        *((did, f"guid-{did}", 2.0, 200) for did in range(499, 400, -1)),
        (400, "guid-x", 30.0, 200),
    )
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    assert (len(_list_requests(redeliver_api)), list(_saved_pending(ledger))) == (2, ["guid-x"])
    assert redeliver_api.attempt_ids == [500]


def test_a_round_after_the_page_cap_continues_from_the_stored_page_cursor(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """The next round starts at page 13, reads to the delivery cursor and moves it (#7920)."""
    redeliver_api.seed(*_failed_entries(1001, 2300))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    _write_cursor(ledger, 1000)
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    redeliver_api.requests.clear()

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    saved = _saved(ledger)
    first, *rest = _list_requests(redeliver_api)
    assert (first.endswith("page=13"), rest, saved["cursor"], saved["page_cursor"]) == (
        True,
        [],
        2300,
        None,
    )


def test_a_newer_success_is_not_undone_by_an_older_failure_on_a_later_round(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """Round one reads the success of a guid at page 12 and stops at the cap. Round two reads an
    older failure of that guid at page 13: the guid is not pending and gets no attempt (#7920)."""
    entries = [(2300 - index, f"guid-{index}", 2.0, 502) for index in range(1300)]
    entries[1150] = (2300 - 1150, "guid-late", 5.0, 200)
    entries[1200] = (2300 - 1200, "guid-late", 10.0, 502)
    redeliver_api.seed(*entries)
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    _write_cursor(ledger, 1000)

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)
    mid_scan = _saved(ledger)
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    saved = _saved(ledger)
    assert "guid-late" in mid_scan["resolved"]
    assert "guid-late" not in mid_scan["pending"]
    assert "guid-late" not in saved["pending"]
    assert 1100 not in redeliver_api.attempt_ids


def test_the_ledger_holds_no_success_record_after_the_scan_ends(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """A scan that reaches the last page clears `resolved` and the page cursor (#7920)."""
    redeliver_api.seed((301, "guid-a", 4.0, 502), (300, "guid-b", 6.0, 200))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    saved = _saved(ledger)
    assert (saved["resolved"], saved["page_cursor"], saved["cursor"]) == ({}, None, 301)


def test_a_list_request_with_a_refused_page_cursor_clears_it_and_reads_the_list_again(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """GitHub answers 404 for the stored page cursor: the row clears it and reads the list again
    from the delivery cursor, so the next round starts with no cursor (#8033)."""
    redeliver_api.seed((102, "guid-a", 5.0, 502), (101, "guid-a", 10.0, 502))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    stale = f"{API}/app/hook/deliveries?per_page={_PAGE_SIZE}&page=13"
    _write_cursor(ledger, 101, page_cursor=stale, scan_newest=150)
    redeliver_api.refusal = lambda request: (
        github_json({"message": "Not Found"}, status=404) if str(request.url) == stale else None
    )

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    saved = _saved(ledger)
    assert (saved["page_cursor"], saved["scan_newest"], redeliver_api.unresolved()) == (
        None,
        None,
        1.0,
    )
    assert _list_requests(redeliver_api) == [
        f"/app/hook/deliveries?per_page={_PAGE_SIZE}&page=13",
        f"/app/hook/deliveries?per_page={_PAGE_SIZE}",
    ]

    redeliver_api.requests.clear()
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=7))

    assert _list_requests(redeliver_api) == [f"/app/hook/deliveries?per_page={_PAGE_SIZE}"]


def test_a_guid_at_the_attempt_cap_with_a_newer_failed_entry_gets_no_attempt(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """Five attempts of one guid fill the cap, and a newer failed delivery of that guid starts no
    further attempt (#8033)."""
    redeliver_api.seed((101, "guid-a", 10.0, 502))
    redeliver_api.attempt_response = httpx2.Response(500, json={})
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME

    for minute in range(5):
        with pytest.raises(GitHubOperationError) as raised:
            redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=minute))
        assert raised.value.details.get("status") == 500
    assert _saved_pending(ledger)["guid-a"]["attempts"] == 5

    redeliver_api.attempt_ids.clear()
    redeliver_api.attempt_response = None
    redeliver_api.seed((102, "guid-a", 5.0, 502), (101, "guid-a", 10.0, 502))
    redeliver_failed_deliveries(ledger_path=ledger, now=NOW + timedelta(minutes=5))

    entry = _saved_pending(ledger)["guid-a"]
    assert (redeliver_api.attempt_ids, entry["id"], entry["attempts"]) == ([], 102, 5)


def test_a_restart_after_the_row_reached_the_cap_sends_no_attempt_for_the_guid(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """A restart reads the count from redeliver.json: a guid at 5 attempts gets no request, and a
    newer failed delivery of it keeps the count (#8033)."""
    redeliver_api.seed((102, "guid-a", 5.0, 502))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    delivered_at = (NOW - timedelta(minutes=10)).isoformat()
    _write_cursor(
        ledger,
        101,
        pending={
            "guid-a": {
                "id": 101,
                "delivered_at": delivered_at,
                "status_code": 502,
                "last_attempt_at": delivered_at,
                "attempts": 5,
                "first_failed_at": delivered_at,
            }
        },
    )

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    entry = _saved_pending(ledger)["guid-a"]
    assert (redeliver_api.attempt_ids, entry["id"], entry["attempts"]) == ([], 102, 5)


def test_a_newer_failed_entry_of_a_guid_with_three_attempts_keeps_the_count(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """GitHub lists a newer failed delivery of a guid that holds 3 attempts. The 40 attempts of the
    round go to the other guids, whose delivery ids are older, so the ledger holds the newer
    delivery of the guid with its 3 attempts, not 0 (#8033)."""
    redeliver_api.seed((300, "guid-a", 5.0, 502), *_failed_entries(200, 239))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    _write_cursor(
        ledger,
        99,
        pending={
            "guid-a": {
                "id": 100,
                "delivered_at": (NOW - timedelta(minutes=10)).isoformat(),
                "status_code": 502,
                "attempts": 3,
            }
        },
    )

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    entry = _saved_pending(ledger)["guid-a"]
    assert (entry["id"], entry["attempts"], redeliver_api.attempt_ids) == (
        300,
        3,
        list(range(200, 240)),
    )


def test_a_newer_failed_entry_of_an_old_guid_keeps_the_first_failed_time(
    redeliver_api: _RedeliverFake,
    tmp_path: Path,
) -> None:
    """GitHub lists a newer failed delivery of a guid whose first failed entry is 2 days old: the
    ledger keeps the first failed time, so the guid ages out on its first entry (#8033)."""
    first_failed_at = NOW - timedelta(days=2)
    redeliver_api.seed((102, "guid-a", 5.0, 502), (101, "guid-a", 10.0, 502))
    ledger = tmp_path / CONST_ROADMAP_REDELIVER_LEDGER_FILENAME
    _write_cursor(
        ledger,
        101,
        pending={
            "guid-a": {
                "id": 101,
                "delivered_at": (NOW - timedelta(minutes=10)).isoformat(),
                "status_code": 502,
                "attempts": 1,
                "first_failed_at": first_failed_at.isoformat(),
            }
        },
    )

    redeliver_failed_deliveries(ledger_path=ledger, now=NOW)

    entry = _saved_pending(ledger)["guid-a"]
    assert (
        entry["id"],
        datetime.fromisoformat(entry["first_failed_at"]),
        redeliver_api.attempt_ids,
    ) == (102, first_failed_at, [102])
