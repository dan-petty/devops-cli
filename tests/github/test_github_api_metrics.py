"""The metrics devops-cli sends about its requests to GitHub (#814).

The rate limiter paces every attempt of a gh command and of the GitHub session, records every
wait before a refused request is sent again, and charges the points each GraphQL answer reports.
Each of these sends its metric, so a dashboard shows the requests, the throttles and the GraphQL
cost. Each request also names its method, and the repository and the job row whose work sent it
(#2475), so an alert on the roadmap Service's writes finds the repository that spent them.
"""

from __future__ import annotations

import json
import subprocess
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from devops_cli.exceptions import GitHubUnreadError
from devops_cli.github.rate_limiter import get_github_rate_limiter, run_gh
from devops_cli.github.request_scope import request_scope
from devops_cli.github.session import get_github_session
from devops_cli.telemetry.instruments import (
    GITHUB_GRAPHQL_POINTS_TOTAL,
    GITHUB_REQUESTS_TOTAL,
    GITHUB_THROTTLE_WAIT,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.otlp import FakeCollector
from tests.support.fakes.process import ProcessAnswer, ProcessFake

_REPO_READ = ["api", "repos/octo/repo"]
_GRAPHQL_READ = ["api", "graphql", "-f", "query={ viewer { login } }"]
_COMMENT = ["api", "-X", "POST", "repos/octo/repo/issues/7/comments", "-f", "body=Hello"]
# The labels of a request that no Service worker and no job row sent.
_UNSCOPED = {"repo": "other", "row": "other"}


@pytest.fixture
def fresh_quotas(clock: ClockFake) -> None:
    """The pinned identity's `core` and `graphql` quotas, fresh, so pacing reads no quota."""
    limiter = get_github_rate_limiter()
    for resource in ("core", "graphql"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=time.time() + 3600)


def _histogram_points(otlp: FakeCollector, name: str) -> list[tuple[dict[str, Any], int, float]]:
    """Each data point of a histogram, as (attributes, count, sum)."""
    found = []
    for metric in otlp.metrics:
        if metric["name"] != name:
            continue
        for point in metric["exponentialHistogram"]["dataPoints"]:
            attrs = {a["key"]: next(iter(a["value"].values())) for a in point["attributes"]}
            found.append((attrs, int(point["count"]), point["sum"]))
    return found


@pytest.mark.usefixtures("fresh_quotas")
def test_a_refused_and_retried_gh_command_counts_two_requests_and_one_wait(
    process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """Each attempt is a request, and the wait before the retry is one throttle observation."""
    cmd = ["api", "-i", "repos/octo/repo"]
    replies = [
        subprocess.CompletedProcess(
            [],
            1,
            stdout="HTTP/2 429 Too Many Requests\r\nRetry-After: 7\r\n\r\n{}",
            stderr="gh: API rate limit exceeded for user ID 1 (HTTP 429)",
        ),
        subprocess.CompletedProcess([], 0, stdout='HTTP/2 200 OK\r\n\r\n{"id": 1}', stderr=""),
    ]
    process_fake.answer(["gh", *cmd], ProcessAnswer(side_effect=lambda _: replies.pop(0)))

    result = run_gh(cmd, max_retries=2)

    assert (
        result.returncode,
        otlp.points(GITHUB_REQUESTS_TOTAL.name),
        _histogram_points(otlp, GITHUB_THROTTLE_WAIT.name),
    ) == (
        0,
        [({"resource": "core", "method": "GET", "status": "none", **_UNSCOPED}, 2.0)],
        [({"resource": "core"}, 1, 7.0)],
    )


@pytest.mark.usefixtures("fresh_quotas")
def test_a_graphql_answer_counts_its_request_and_the_points_it_reports(
    process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """A GraphQL request is counted on its own resource, and its points come from `rateLimit`."""
    reset_at = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    answer = {
        "data": {
            "viewer": {"login": "octocat"},
            "rateLimit": {"cost": 3, "remaining": 4997, "limit": 5000, "resetAt": reset_at},
        }
    }
    process_fake.answer(["gh", *_GRAPHQL_READ], ProcessAnswer(stdout=json.dumps(answer)))

    run_gh(_GRAPHQL_READ)

    assert (
        otlp.points(GITHUB_REQUESTS_TOTAL.name),
        otlp.points(GITHUB_GRAPHQL_POINTS_TOTAL.name),
        _histogram_points(otlp, GITHUB_THROTTLE_WAIT.name),
    ) == (
        [({"resource": "graphql", "method": "POST", "status": "none", **_UNSCOPED}, 1.0)],
        [({"row": "other"}, 3.0)],
        [],
    )


def test_a_session_request_refused_once_counts_two_requests_and_its_wait(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """The GitHub session's attempts and retry wait are counted as a gh command's are."""
    github_api.route(
        "GET",
        "/user",
        github_json({"message": "slow down"}, status=429, headers={"retry-after": "1"}),
        github_json({"login": "octocat"}),
    )

    get_github_session().rest("GET", "/user")

    assert (
        otlp.points(GITHUB_REQUESTS_TOTAL.name),
        _histogram_points(otlp, GITHUB_THROTTLE_WAIT.name),
    ) == (
        [
            ({"resource": "core", "method": "GET", "status": "429", **_UNSCOPED}, 1.0),
            ({"resource": "core", "method": "GET", "status": "200", **_UNSCOPED}, 1.0),
        ],
        [({"resource": "core"}, 1, 1.0)],
    )


@pytest.mark.usefixtures("fresh_quotas")
def test_a_write_of_a_job_row_counts_its_method_repository_and_row(
    process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """A comment that a job row writes for the repository of a Service worker counts under its
    method, the repository and the row. A row's scope keeps the repository of the worker's."""
    process_fake.answer(["gh", *_COMMENT], ProcessAnswer(stdout='{"id": 1}'))

    with request_scope(repo="octo/repo"), request_scope(row="refine"):
        run_gh(_COMMENT)
    run_gh(_COMMENT)

    assert otlp.points(GITHUB_REQUESTS_TOTAL.name) == [
        (
            {
                "resource": "core",
                "method": "POST",
                "status": "none",
                "repo": "octo/repo",
                "row": "refine",
            },
            1.0,
        ),
        ({"resource": "core", "method": "POST", "status": "none", **_UNSCOPED}, 1.0),
    ]


@pytest.mark.usefixtures("fresh_quotas")
@pytest.mark.parametrize(
    ("command", "method"),
    [(["issue", "comment", "7", "--body", "Hello"], "POST"), (["issue", "list"], "GET")],
    ids=["write", "read"],
)
def test_a_gh_command_other_than_gh_api_counts_as_post_when_it_writes_and_get_when_it_reads(
    process_fake: ProcessFake, otlp: FakeCollector, command: list[str], method: str
) -> None:
    """gh chooses the requests of its own commands, so the method of such a command is the one
    its write or read classification gives."""
    process_fake.answer(["gh", *command], ProcessAnswer(stdout="[]"))

    run_gh(command)

    assert [labels["method"] for labels, _ in otlp.points(GITHUB_REQUESTS_TOTAL.name)] == [method]


def test_a_session_request_counts_the_scope_of_the_thread_that_sent_it(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """The session paces each request in a thread of its portal, and the request still counts
    under the repository and the row of the thread that sent it."""
    github_api.route("PATCH", "/repos/octo/repo/issues/7", github_json({"number": 7}))

    with request_scope(repo="octo/repo", row="intake"):
        get_github_session().rest("PATCH", "/repos/octo/repo/issues/7", body={"title": "T"})

    assert otlp.points(GITHUB_REQUESTS_TOTAL.name) == [
        (
            {
                "resource": "core",
                "method": "PATCH",
                "status": "200",
                "repo": "octo/repo",
                "row": "intake",
            },
            1.0,
        )
    ]


def test_a_304_answer_counts_once_with_status_304(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """A conditional GET that GitHub answers 304 is one paced request with status 304. The first
    GET of that URL is one request with status 200."""
    etag = {"etag": '"v1"'}
    github_api.route(
        "GET",
        "/user",
        github_json({"login": "octocat"}, headers=etag),
        github_json({"login": "octocat"}, headers=etag),
    )
    session = get_github_session()

    session.rest("GET", "/user")
    session.rest("GET", "/user")

    assert otlp.points(GITHUB_REQUESTS_TOTAL.name) == [
        ({"resource": "core", "method": "GET", "status": "200", **_UNSCOPED}, 1.0),
        ({"resource": "core", "method": "GET", "status": "304", **_UNSCOPED}, 1.0),
    ]


def test_a_get_that_loses_its_connection_counts_each_attempt_with_its_status(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """A lost GET is sent again (#3506). The lost attempt counts with status none, and the attempt
    that gets the answer counts with its status."""
    github_api.route("GET", "/user", httpx2.RemoteProtocolError, github_json({"login": "octocat"}))

    get_github_session().rest("GET", "/user")

    assert otlp.points(GITHUB_REQUESTS_TOTAL.name) == [
        ({"resource": "core", "method": "GET", "status": "none", **_UNSCOPED}, 1.0),
        ({"resource": "core", "method": "GET", "status": "200", **_UNSCOPED}, 1.0),
    ]


def test_a_request_that_gets_no_answer_counts_with_status_none(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """A read timeout gets no answer, so its one paced attempt counts with status none, and
    the error still reaches the caller."""
    github_api.route("GET", "/user", httpx2.ReadTimeout)

    with pytest.raises(GitHubUnreadError) as raised:
        get_github_session().rest("GET", "/user")

    assert (
        (type(raised.value), raised.value.error_code, raised.value.exit_code),
        otlp.points(GITHUB_REQUESTS_TOTAL.name),
    ) == (
        (GitHubUnreadError, "GITHUB_UNREAD", 1),
        [({"resource": "core", "method": "GET", "status": "none", **_UNSCOPED}, 1.0)],
    )


def _latest_resource_gauges(otlp: FakeCollector, resource: str) -> dict[str, float]:
    from devops_cli.telemetry.instruments import (
        GITHUB_RATE_LIMIT_LIMIT,
        GITHUB_RATE_LIMIT_REMAINING,
        GITHUB_RATE_LIMIT_RESET,
        GITHUB_RATE_LIMIT_USED,
    )

    found: dict[str, float] = {}
    for metric_name in (
        GITHUB_RATE_LIMIT_LIMIT.name,
        GITHUB_RATE_LIMIT_REMAINING.name,
        GITHUB_RATE_LIMIT_USED.name,
        GITHUB_RATE_LIMIT_RESET.name,
    ):
        pts = [val for attrs, val in otlp.points(metric_name) if attrs.get("resource") == resource]
        if pts:
            found[metric_name] = pts[-1]
    return found


def test_session_response_headers_emit_rate_limit_gauges(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """A session response carrying all five x-ratelimit headers sets the four gauges (#4752)."""
    from devops_cli.telemetry.instruments import (
        GITHUB_RATE_LIMIT_LIMIT,
        GITHUB_RATE_LIMIT_REMAINING,
        GITHUB_RATE_LIMIT_RESET,
        GITHUB_RATE_LIMIT_USED,
    )

    github_api.route(
        "GET",
        "/user",
        github_json(
            {"login": "octocat"},
            headers={
                "x-ratelimit-limit": "5000",
                "x-ratelimit-remaining": "4958",
                "x-ratelimit-used": "42",
                "x-ratelimit-reset": "1767225600",
                "x-ratelimit-resource": "core",
            },
        ),
    )

    get_github_session().rest("GET", "/user")

    assert _latest_resource_gauges(otlp, "core") == {
        GITHUB_RATE_LIMIT_LIMIT.name: 5000.0,
        GITHUB_RATE_LIMIT_REMAINING.name: 4958.0,
        GITHUB_RATE_LIMIT_USED.name: 42.0,
        GITHUB_RATE_LIMIT_RESET.name: 1767225600.0,
    }


@pytest.mark.usefixtures("fresh_quotas")
def test_run_gh_headers_emit_rate_limit_gauges(
    process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """`run_gh` output holding all five header lines sets the four gauges for the header resource."""
    from devops_cli.telemetry.instruments import (
        GITHUB_RATE_LIMIT_LIMIT,
        GITHUB_RATE_LIMIT_REMAINING,
        GITHUB_RATE_LIMIT_RESET,
        GITHUB_RATE_LIMIT_USED,
    )

    cmd = ["api", "-i", "repos/octo/repo"]
    header_block = "\n".join(
        [
            "HTTP/2 200 OK",
            "x-ratelimit-limit: 5000",
            "x-ratelimit-remaining: 4958",
            "x-ratelimit-used: 42",
            "x-ratelimit-reset: 1767225600",
            "x-ratelimit-resource: core",
            "",
            '{"id": 1}',
        ]
    )
    process_fake.answer(["gh", *cmd], ProcessAnswer(stdout=header_block))

    run_gh(cmd)

    assert _latest_resource_gauges(otlp, "core") == {
        GITHUB_RATE_LIMIT_LIMIT.name: 5000.0,
        GITHUB_RATE_LIMIT_REMAINING.name: 4958.0,
        GITHUB_RATE_LIMIT_USED.name: 42.0,
        GITHUB_RATE_LIMIT_RESET.name: 1767225600.0,
    }


@pytest.mark.usefixtures("fresh_quotas")
def test_partial_rate_limit_headers_update_only_present_gauges(
    github_api: GitHubApiFake, process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """Partial header answers update only present gauges and leave absent gauges untouched."""
    from devops_cli.telemetry import get_tracer
    from devops_cli.telemetry.instruments import (
        GITHUB_RATE_LIMIT_LIMIT,
        GITHUB_RATE_LIMIT_REMAINING,
        GITHUB_RATE_LIMIT_RESET,
        GITHUB_RATE_LIMIT_USED,
    )

    future_reset = int(time.time()) + 3600
    github_api.route(
        "GET",
        "/user",
        github_json(
            {"login": "octocat"},
            headers={
                "x-ratelimit-limit": "5000",
                "x-ratelimit-remaining": "4958",
                "x-ratelimit-used": "42",
                "x-ratelimit-reset": str(future_reset),
                "x-ratelimit-resource": "core",
            },
        ),
        github_json(
            {"login": "octocat"},
            headers={
                "x-ratelimit-limit": "5000",
                "x-ratelimit-remaining": "4900",
                "x-ratelimit-resource": "core",
            },
        ),
    )

    get_github_session().rest("GET", "/user")
    get_tracer().flush()
    get_github_session().rest("GET", "/user")

    assert _latest_resource_gauges(otlp, "core") == {
        GITHUB_RATE_LIMIT_LIMIT.name: 5000.0,
        GITHUB_RATE_LIMIT_REMAINING.name: 4900.0,
        GITHUB_RATE_LIMIT_USED.name: 42.0,
        GITHUB_RATE_LIMIT_RESET.name: float(future_reset),
    }

    cmd = ["api", "-i", "repos/octo/repo"]
    process_fake.answer(
        ["gh", *cmd],
        ProcessAnswer(
            stdout='HTTP/2 200 OK\nx-ratelimit-remaining: 4850\nx-ratelimit-limit: 5000\n\n{"id": 1}'
        ),
    )
    run_gh(cmd)

    assert _latest_resource_gauges(otlp, "core") == {
        GITHUB_RATE_LIMIT_LIMIT.name: 5000.0,
        GITHUB_RATE_LIMIT_REMAINING.name: 4850.0,
        GITHUB_RATE_LIMIT_USED.name: 42.0,
        GITHUB_RATE_LIMIT_RESET.name: float(future_reset),
    }


def test_headerless_answer_emits_no_rate_limit_gauges(
    github_api: GitHubApiFake, otlp: FakeCollector
) -> None:
    """An answer carrying no rate-limit header leaves all rate-limit gauges unemitted."""
    github_api.route("GET", "/user", github_json({"login": "octocat"}))

    get_github_session().rest("GET", "/user")

    assert _latest_resource_gauges(otlp, "core") == {}


def test_rate_limit_refresh_emits_gauges_per_resource(
    process_fake: ProcessFake, otlp: FakeCollector
) -> None:
    """Refreshing `gh api rate_limit` emits all four gauges for each reported resource."""
    from devops_cli.telemetry.instruments import (
        GITHUB_RATE_LIMIT_LIMIT,
        GITHUB_RATE_LIMIT_REMAINING,
        GITHUB_RATE_LIMIT_RESET,
        GITHUB_RATE_LIMIT_USED,
    )

    payload = {
        "resources": {
            "core": {"limit": 5000, "used": 10, "remaining": 4990, "reset": 1767225600},
            "graphql": {"limit": 5000, "used": 66, "remaining": 4934, "reset": 1767225600},
        }
    }
    process_fake.answer(["gh", "api", "rate_limit"], ProcessAnswer(stdout=json.dumps(payload)))

    run_gh(["api", "rate_limit"])

    assert _latest_resource_gauges(otlp, "graphql") == {
        GITHUB_RATE_LIMIT_LIMIT.name: 5000.0,
        GITHUB_RATE_LIMIT_REMAINING.name: 4934.0,
        GITHUB_RATE_LIMIT_USED.name: 66.0,
        GITHUB_RATE_LIMIT_RESET.name: 1767225600.0,
    }


def test_session_request_seconds_is_observed_with_resource_method_and_row(
    github_api: GitHubApiFake,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`SessionGitHubAPI._request` observes HTTP attempt duration with resource, method, and row (#9216)."""
    from devops_cli.github import session_transport
    from devops_cli.telemetry.instruments import GITHUB_SESSION_REQUEST_SECONDS

    now = [100.0]
    monkeypatch.setattr(session_transport.time, "perf_counter", lambda: now[0])

    def _slow_reply(request: httpx2.Request) -> httpx2.Response | None:
        if request.method == "GET" and request.url.path == "/user":
            now[0] += 0.5
            return github_json({"login": "octocat"})
        return None

    github_api.serve(_slow_reply)

    with request_scope(repo="example/app", row="watch"):
        get_github_session().rest("GET", "/user")

    points = _histogram_points(otlp, GITHUB_SESSION_REQUEST_SECONDS.name)
    assert len(points) == 1
    attrs, count, total = points[0]
    assert attrs == {"resource": "core", "method": "GET", "row": "watch"}
    assert count == 1
    assert total >= 0.5


def test_graphql_points_row_charged_in_session(
    github_api: GitHubApiFake,
    otlp: FakeCollector,
) -> None:
    """`GitHubClient.graphql` charges `data.rateLimit.cost` with the active `row` label (#9216)."""
    import time

    from devops_cli.github.rate_limiter import identity_rate_limiter

    reset_at = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    answer = {
        "data": {
            "viewer": {"login": "octocat"},
            "rateLimit": {"cost": 3, "remaining": 4997, "limit": 5000, "resetAt": reset_at},
        }
    }
    github_api.route("POST", "/graphql", github_json(answer))
    identity_rate_limiter(get_github_session().identity.key).update_quota(
        "graphql", remaining=5000, limit=5000, reset_epoch=time.time() + 3600
    )

    with request_scope(repo="example/app", row="watch"):
        get_github_session().client.graphql("query { viewer { login } }")

    assert otlp.points(GITHUB_GRAPHQL_POINTS_TOTAL.name) == [({"row": "watch"}, 3.0)]


def test_graphql_ratelimit_selection_is_shared_across_service_queries() -> None:
    """Service row GraphQL queries share `GRAPHQL_RATE_LIMIT_SELECTION` with no duplicate copy (#9216)."""
    from pathlib import Path

    from devops_cli.github.pr_threads import _QUERY_GET_REVIEW_THREADS
    from devops_cli.github.project_read import BOARD_ITEMS_QUERY
    from devops_cli.github.rate_limiter import GRAPHQL_RATE_LIMIT_SELECTION
    from devops_cli.roadmap.judge_verdict import _ITEM_TIMELINE_QUERY
    from devops_cli.roadmap.pr_verdict import _SEARCH_QUERY
    from devops_cli.roadmap.stage.stage_overlap import _OPEN_PULLS_QUERY
    from devops_cli.roadmap.steps.review_facts import _GRAPH_QUERY
    from devops_cli.roadmap.stores.github_store import _IS_PRIVATE_QUERY, _REPOSITORY
    from devops_cli.roadmap.watch_row import _OPEN_ROADMAP_PULLS_QUERY

    for query in (
        _IS_PRIVATE_QUERY,
        _OPEN_ROADMAP_PULLS_QUERY,
        BOARD_ITEMS_QUERY,
        _QUERY_GET_REVIEW_THREADS,
        _OPEN_PULLS_QUERY,
        _SEARCH_QUERY,
        _ITEM_TIMELINE_QUERY,
        _GRAPH_QUERY,
    ):
        assert GRAPHQL_RATE_LIMIT_SELECTION in query
    assert "rateLimit" in _REPOSITORY

    src_root = Path(__file__).resolve().parents[2] / "src" / "devops_cli"
    literal_files = [
        p.relative_to(src_root).as_posix()
        for p in src_root.rglob("*.py")
        if "rateLimit {" in p.read_text(encoding="utf-8")
    ]
    assert literal_files == ["github/rate_limiter.py"]
