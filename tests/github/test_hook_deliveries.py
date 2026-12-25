"""App webhook failed delivery reporting via GET /app/hook/deliveries (#4417)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from devops_cli.config.constants import CONST_GITHUB_APP_PRIVATE_KEY_ENV
from devops_cli.config.defaults import (
    DEFAULT_SERVICE_HOOK_DELIVERY_CACHE_MINUTES,
    DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES,
    DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE,
)
from devops_cli.exceptions import GitHubOperationError
from devops_cli.github.hook_deliveries import report_delivery_failures, reset_delivery_reads
from devops_cli.telemetry.instruments import SERVICE_WEBHOOK_DELIVERY_FAILURES
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import API, GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector, gauge_value
from tests.support.roadmap_run import NOW, REPO

pytestmark = pytest.mark.usefixtures("keyring_store")

OTHER_REPO = "example/other"
REPO_ID = 101
OTHER_REPO_ID = 102
REPO_IDS = {REPO: REPO_ID, OTHER_REPO: OTHER_REPO_ID}


_OTLP: FakeCollector | None = None


@pytest.fixture(autouse=True)
def _clean_state(
    onboard_app_key: str,
    config: Any,
    monkeypatch: pytest.MonkeyPatch,
    otlp: FakeCollector,
) -> None:
    """Reset delivery cursors and configure the Service GitHub App for App JWT reads. Each test
    reads the gauge samples it exported from the OTLP export."""
    global _OTLP
    _OTLP = otlp
    reset_delivery_reads()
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

    def seed(self, *deliveries: tuple[Any, ...]) -> None:
        """Seed `(delivery_id, minutes_ago, status_code, repo_full_name[, guid])` entries, newest
        first. The list names the repository of a delivery by its id, and a delivery with no
        repository has none. A delivery with no `guid` gets one that no other delivery has."""
        self.items = [
            (
                {
                    "id": did,
                    "guid": guid[0] if guid else f"guid-{did}",
                    "delivered_at": (NOW - timedelta(minutes=mins))
                    .isoformat(timespec="milliseconds")
                    .replace("+00:00", "Z"),
                    "status_code": code,
                    "repository_id": None if repo is None else REPO_IDS[repo],
                },
                repo,
            )
            for did, mins, code, repo, *guid in deliveries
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
        return github_json({"message": "Not Found"}, status=404)


@pytest.fixture
def app_deliveries(github_api: GitHubApiFake) -> _AppHookDeliveriesFake:
    fake = _AppHookDeliveriesFake()
    github_api.serve(fake.answer)
    return fake


def _hold_ends(clock: ClockFake) -> None:
    """Let the hold of the delivery list end, as the interval of the row does between 2 rounds."""
    clock.sleep(DEFAULT_SERVICE_HOOK_DELIVERY_CACHE_MINUTES * 60)


def _newest(repo: str, code: str) -> float | None:
    """The value of the newest exported sample of the delivery failures gauge, or None."""
    assert _OTLP is not None
    return gauge_value(_OTLP, SERVICE_WEBHOOK_DELIVERY_FAILURES.name, {"repo": repo, "code": code})


def _failures(code: str) -> float | None:
    return _newest(REPO, code)


def test_app_deliveries_filter_to_repository_and_ignore_repository_routes(
    app_deliveries: _AppHookDeliveriesFake,
    github_api: GitHubApiFake,
) -> None:
    """Reads GET /app/hook/deliveries only, counting the failures that name the id of REPO, and
    sends no request for the detail of a delivery (#4118)."""
    app_deliveries.seed(
        (1, 1, 403, REPO),
        (2, 2, 202, REPO),
        (3, 3, 502, OTHER_REPO),
        (4, 4, 403, REPO),
        (5, 5, 500, None),
        (6, 20, 403, REPO),
    )

    failed = report_delivery_failures(REPO, NOW, REPO_ID)

    assert dict(failed) == {"403": 2}
    assert _failures("403") == 2.0
    assert _failures("202") is None
    assert _failures("502") is None
    assert not any("/hooks" in url for url in github_api.requested)
    assert (
        f"/app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
        in app_deliveries.requested
    )
    assert app_deliveries.requested == [
        f"/app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"
    ]


def test_a_good_read_that_finds_no_failure_sends_a_zero_sample(
    app_deliveries: _AppHookDeliveriesFake,
    otlp: FakeCollector,
) -> None:
    """The metrics pod that finds no failed delivery sends 0 with the code `none`. It knows no code
    of an earlier pod, so it cannot send 0 for that code (#11126)."""
    app_deliveries.seed(*((number, 1, 403, REPO) for number in range(8)))
    report_delivery_failures(REPO, NOW, REPO_ID)
    reset_delivery_reads()

    app_deliveries.seed((8, -12, 202, REPO), (9, 3, 202, REPO))
    failed = report_delivery_failures(REPO, NOW + timedelta(minutes=13), REPO_ID)

    assert dict(failed) == {}
    assert otlp.points(SERVICE_WEBHOOK_DELIVERY_FAILURES.name) == [
        ({"repo": REPO, "code": "403"}, 8.0),
        ({"repo": REPO, "code": "none"}, 0.0),
    ]
    assert SERVICE_WEBHOOK_DELIVERY_FAILURES.name not in GLOBAL_METRICS.export_prometheus_text()


def test_a_read_counts_across_pages_since_last_good_read(
    app_deliveries: _AppHookDeliveriesFake,
    clock: ClockFake,
) -> None:
    """Pagination follows rel=next links until a delivery precedes the last good read."""
    burst = [(1000 + i, i / 10, 403, REPO) for i in range(100)]
    older = [(2001, 22, 502, REPO), (2002, 29, 403, REPO), (2003, 31, 403, REPO)]
    app_deliveries.seed(*burst, (1999, 21, 202, REPO), *older)
    app_deliveries.list_override = [github_json([])]
    report_delivery_failures(REPO, NOW - timedelta(minutes=30), REPO_ID)
    _hold_ends(clock)

    failed = report_delivery_failures(REPO, NOW, REPO_ID)

    assert dict(failed) == {"403": 101, "502": 1}
    assert any("cursor=v1_100" in req for req in app_deliveries.requested)


def test_a_failed_read_keeps_last_good_timestamp_and_untrusted_origin_raises(
    app_deliveries: _AppHookDeliveriesFake,
    caplog: pytest.LogCaptureFixture,
    clock: ClockFake,
) -> None:
    """Failed reads keep the previous window start, cap pages, and reject non-GitHub Link origins."""
    app_deliveries.seed((1, 1, 202, REPO), (2, 25, 403, REPO), (3, 45, 403, REPO))
    app_deliveries.list_override = [
        github_json([]),
        github_json({"message": "Forbidden"}, status=403),
    ]
    report_delivery_failures(REPO, NOW - timedelta(minutes=40), REPO_ID)
    _hold_ends(clock)
    with pytest.raises(GitHubOperationError, match=r"403|Forbidden"):
        report_delivery_failures(REPO, NOW - timedelta(minutes=20), REPO_ID)

    failed = report_delivery_failures(REPO, NOW, REPO_ID)
    assert dict(failed) == {"403": 1}

    reset_delivery_reads()
    app_deliveries.seed((10, 1, 403, REPO))
    app_deliveries.next_link_override = "https://example.com/app/hook/deliveries?cursor=v1_1"
    with pytest.raises(GitHubOperationError, match="another origin"):
        report_delivery_failures(REPO, NOW, REPO_ID)

    app_deliveries.next_link_override = None
    pages = DEFAULT_SERVICE_HOOK_DELIVERY_MAX_PAGES
    size = DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE
    app_deliveries.seed(*[(100 + i, 1 + i / 100, 202, REPO) for i in range(size * (pages + 1))])
    with caplog.at_level(logging.WARNING):
        report_delivery_failures(REPO, NOW, REPO_ID)
    assert any(f"stopped after {pages} pages" in rec.getMessage() for rec in caplog.records)


def _gauge(repo: str, code: str) -> float | None:
    return _newest(repo, code)


def test_two_repositories_in_one_interval_share_one_read_of_the_list(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """The list is App-wide, so the second repository of a round reads no list, and each gauge
    holds the failures with the id of its repository by status code (#4118)."""
    app_deliveries.seed(
        (1, 1, 403, REPO),
        (2, 2, 502, REPO),
        (3, 3, 403, OTHER_REPO),
        (4, 4, 202, OTHER_REPO),
        (5, 5, 500, None),
    )

    report_delivery_failures(REPO, NOW, REPO_ID)
    report_delivery_failures(OTHER_REPO, NOW + timedelta(minutes=1), OTHER_REPO_ID)

    assert (
        app_deliveries.requested,
        [(_gauge(r, c)) for r, c in ((REPO, "403"), (REPO, "502"), (OTHER_REPO, "403"))],
        _gauge(OTHER_REPO, "502"),
    ) == (
        [f"/app/hook/deliveries?per_page={DEFAULT_SERVICE_HOOK_DELIVERY_PAGE_SIZE}"],
        [1.0, 1.0, 1.0],
        None,
    )


def test_the_list_is_read_again_when_the_hold_ends(
    app_deliveries: _AppHookDeliveriesFake,
    clock: ClockFake,
) -> None:
    """A round after the interval of the row reads the list again and counts a new failure."""
    app_deliveries.seed((1, 1, 403, REPO))
    report_delivery_failures(REPO, NOW, REPO_ID)
    _hold_ends(clock)
    app_deliveries.seed((2, -12, 403, REPO), (1, 1, 403, REPO))

    failed = report_delivery_failures(REPO, NOW + timedelta(minutes=13), REPO_ID)

    assert (len(app_deliveries.requested), dict(failed)) == (2, {"403": 2})


def test_a_round_that_asks_for_an_older_start_reads_the_list_again(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """A held list holds the deliveries from its start on. A repository that counts from an earlier
    time, as a repository after a stop of its row, gets a read that reaches back to it."""
    app_deliveries.seed((1, 1, 403, REPO), (2, 20, 403, OTHER_REPO), (3, 40, 403, OTHER_REPO))
    report_delivery_failures(REPO, NOW, REPO_ID)
    report_delivery_failures(OTHER_REPO, NOW - timedelta(minutes=30), OTHER_REPO_ID)

    assert (len(app_deliveries.requested), _gauge(OTHER_REPO, "403")) == (2, 2.0)


def test_a_repository_with_no_id_is_refused_before_any_read(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """With no id, a failure could not be told from that of another repository: the row fails."""
    app_deliveries.seed((1, 1, 403, REPO))

    with pytest.raises(GitHubOperationError, match="gave no id"):
        report_delivery_failures(REPO, NOW, 0)

    assert app_deliveries.requested == []


def test_the_documented_item_of_the_list_is_a_delivery(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """The item that GitHub documents for `GET /app/hook/deliveries` validates, with its `guid`."""
    app_deliveries.list_override = [
        github_json(
            [
                {
                    "id": 12345678,
                    "guid": "0b989ba4-242f-11e5-81e1-c7b6966d2516",
                    "delivered_at": (NOW - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
                    "redelivery": False,
                    "duration": 0.27,
                    "status": "OK",
                    "status_code": 403,
                    "event": "issues",
                    "action": "opened",
                    "installation_id": 123,
                    "repository_id": REPO_ID,
                    "throttled_at": None,
                }
            ]
        )
    ]

    assert dict(report_delivery_failures(REPO, NOW, REPO_ID)) == {"403": 1}


def test_a_failed_delivery_that_a_later_2xx_of_its_guid_resolved_is_not_counted(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """The redelivery of g2 got 202, so only the failure of g1 counts."""
    app_deliveries.seed(
        (3, 1, 202, REPO, "g2"),
        (2, 2, 403, REPO, "g2"),
        (1, 3, 403, REPO, "g1"),
    )

    report_delivery_failures(REPO, NOW, REPO_ID)

    assert _failures("403") == 1.0


def test_a_failure_after_an_earlier_2xx_of_its_guid_is_counted(
    app_deliveries: _AppHookDeliveriesFake,
) -> None:
    """A 202 of g1 that is older than its failure resolves nothing."""
    app_deliveries.seed((2, 1, 502, REPO, "g1"), (1, 2, 202, REPO, "g1"))

    report_delivery_failures(REPO, NOW, REPO_ID)

    assert _failures("502") == 1.0
