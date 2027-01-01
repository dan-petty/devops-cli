"""CLI tests of `devops roadmap step release-check`, the step that CronJob `roadmap-release-check`
runs after a release goes live (#12179)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

import httpx2
import pytest

from devops_cli.config.constants import CONST_SERVICE_METRIC_BUDGET_LIMIT
from devops_cli.github import rate_limiter
from tests.support.fakes.github import PacedClock, github_json

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]

_REPO: Final[str] = "dan-petty/devops-cli"
_ISSUE_REPO: Final[str] = "octocat/Hello-World"
_PROMETHEUS: Final[str] = "http://prometheus.example.com:9090"
_LOKI: Final[str] = "http://loki.example.com:3100"
_GH_API: Final[str] = "https://api.github.com"
_SHA: Final[str] = "a" * 40
_RELEASE_ID: Final[int] = 77
_ISSUE_NUMBER: Final[int] = 900


@pytest.fixture(autouse=True)
def _pace_github_without_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rate_limiter, "clock", PacedClock([]))


class _Cluster:
    """Prometheus, Loki and GitHub around one release that went live `age` minutes ago. `values`
    replaces the answer of each query that holds its key; None is an answer with no series."""

    def __init__(self, web: WebFake, *, age: int = 45) -> None:
        self.live_at = datetime.now(UTC) - timedelta(minutes=age)
        self.values: dict[str, str | None] = {}
        self.body = "## Notes"
        self.issues: list[dict[str, Any]] = []
        self.web = web
        limiter = rate_limiter.get_github_rate_limiter()
        for resource in ("core", "search"):
            limiter.update_quota(
                resource, remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
            )
        web.serve(self._answer)

    def writes(self) -> list[tuple[str, str]]:
        """The method and the URL of each request that writes."""
        return [(req.method, str(req.url)) for req in self.web.recorded if req.method != "GET"]

    def _answer(self, req: httpx2.Request) -> httpx2.Response | None:
        url = str(req.url).split("?", 1)[0]
        if url in (f"{_PROMETHEUS}/api/v1/query", f"{_LOKI}/loki/api/v1/query"):
            return github_json(self._vector(req.url.params["query"]))
        if (req.method, url) == ("PATCH", f"{_GH_API}/repos/{_REPO}/releases/{_RELEASE_ID}"):
            self.body = json.loads(req.content)["body"]
            return github_json({"id": _RELEASE_ID})
        if (req.method, url) == ("POST", f"{_GH_API}/repos/{_ISSUE_REPO}/issues"):
            issue = {"number": _ISSUE_NUMBER, "state": "open", **json.loads(req.content)}
            self.issues.append({"number": _ISSUE_NUMBER, "state": "open", "body": issue["body"]})
            return github_json(issue, status=201)
        answers: dict[str, Any] = {
            f"{_GH_API}/repos/{_REPO}/deployments": [
                {"sha": _SHA, "created_at": self.live_at.isoformat()}
            ],
            f"{_GH_API}/repos/{_REPO}/tags": [{"name": "v1.2.3", "commit": {"sha": _SHA}}],
            f"{_GH_API}/repos/{_REPO}/releases/tags/v1.2.3": {
                "id": _RELEASE_ID,
                "body": self.body,
            },
            f"{_GH_API}/search/issues": {
                "total_count": len(self.issues),
                "incomplete_results": False,
                "items": self.issues,
            },
        }
        return github_json(answers[url]) if req.method == "GET" and url in answers else None

    def _vector(self, query: str) -> dict[str, Any]:
        """The answer of a query: a healthy release, with the changes of `values`."""
        labels, value = _healthy(query, self.live_at)
        changed = next((key for key in self.values if key in query), None)
        found = value if changed is None else self.values[changed]
        series = [{"metric": m, "value": [0, found]} for m in labels] if found is not None else []
        return {"status": "success", "data": {"resultType": "vector", "result": series}}


def _healthy(query: str, live_at: datetime) -> tuple[list[dict[str, str]], str]:
    """The labels of the series and their value for `query` of a release that passes."""
    if "Watchdog" in query:
        return [{"alertname": "Watchdog"}], "1"
    if "sweep_last_success" in query:
        repos = [{"repo": name.casefold()} for name in (_REPO, _ISSUE_REPO)]
        return repos, str((live_at + timedelta(minutes=12)).timestamp())
    return [{}], "0" if "restarts_total" in query or "detected_level" in query else "1"


def _configure(config: Callable[..., Any], **release_check: Any) -> None:
    config(
        service={"repos": [_REPO, _ISSUE_REPO]},
        prometheus={"url": _PROMETHEUS},
        loki={"url": _LOKI},
        roadmap={"incident": {"issue_repo": _ISSUE_REPO}, "release_check": release_check},
    )


@pytest.fixture
def check_on(config: Callable[..., Any]) -> None:
    """The step in mode `on`, with a limit of 10 error lines."""
    _configure(config, mode="on", max_error_lines=10)


def _run(cli: Cli, *options: str) -> dict[str, Any]:
    result = cli("roadmap", "step", "release-check", *options)
    assert result.exit_code == 0, result.output
    payload: dict[str, Any] = json.loads(result.stdout)
    return payload


@pytest.mark.usefixtures("check_on")
def test_a_release_that_passes_gets_one_line(cli: Cli, web: WebFake) -> None:
    """A release that passes gets one line in its GitHub release, and a second run adds none and
    opens no issue (#12179)."""
    cluster = _Cluster(web)

    first = _run(cli, "--confirm")
    second = _run(cli, "--confirm")

    assert (first["result"], first["marked"], second["marked"]) == ("passed", True, False)
    assert cluster.body.count("**Live check passed:**") == 1
    assert cluster.body.startswith("## Notes\n")
    assert cluster.writes() == [("PATCH", f"{_GH_API}/repos/{_REPO}/releases/{_RELEASE_ID}")]


@pytest.mark.usefixtures("check_on")
@pytest.mark.parametrize("state", ["open", "closed"])
def test_a_failed_check_opens_one_issue(cli: Cli, web: WebFake, state: str) -> None:
    """A failed check opens one issue in `roadmap.incident.issue_repo` that names the release and
    the check. A second run finds the issue, open or closed, and writes nothing (#12179)."""
    cluster = _Cluster(web)
    cluster.values["restarts_total"] = "2"

    first = _run(cli, "--confirm")
    cluster.issues[0]["state"] = state
    _run(cli, "--confirm")

    assert first["result"] == "failed"
    assert first["issue"] == f"{_ISSUE_REPO}#{_ISSUE_NUMBER}"
    assert cluster.writes() == [("POST", f"{_GH_API}/repos/{_ISSUE_REPO}/issues")]
    body = cluster.issues[0]["body"]
    assert "v1.2.3" in body
    assert "| Restarts | failed | 2 container restarts |" in body


@pytest.mark.usefixtures("check_on")
def test_a_missing_metric_is_no_data_and_opens_the_issue(cli: Cli, web: WebFake) -> None:
    """A release whose version sends no metrics gets the result `no_data`, not a pass
    (#12179)."""
    cluster = _Cluster(web)
    cluster.values[CONST_SERVICE_METRIC_BUDGET_LIMIT] = None

    payload = _run(cli, "--confirm")

    assert payload["result"] == "no_data"
    assert cluster.writes() == [("POST", f"{_GH_API}/repos/{_ISSUE_REPO}/issues")]


@pytest.mark.usefixtures("check_on")
def test_each_query_reads_the_end_of_the_window(cli: Cli, web: WebFake) -> None:
    """Each query of the check reads the time 30 minutes after the release went live, so a later
    run gives the same answer (#12179)."""
    cluster = _Cluster(web, age=80)

    _run(cli)

    end = str(int((cluster.live_at + timedelta(minutes=30)).timestamp()))
    times = [req.url.params["time"] for req in web.sent if req.url.path.endswith("/query")]
    assert times == [end] * 8


@pytest.mark.usefixtures("check_on")
def test_a_release_before_its_window_ends_reads_no_metric(cli: Cli, web: WebFake) -> None:
    """A release that runs for 10 minutes is not due, and the step reads only GitHub (#12179)."""
    _Cluster(web, age=10)

    payload = _run(cli, "--confirm")

    assert (payload["result"], payload["release"]) == ("idle", None)
    assert {req.url.host for req in web.sent} == {"api.github.com"}


@pytest.mark.parametrize("options", [(), ("--confirm",)], ids=["no-confirm", "confirm"])
def test_mode_plan_writes_nothing(
    cli: Cli, web: WebFake, config: Callable[..., Any], options: tuple[str, ...]
) -> None:
    """Mode `plan` prints the result of a failed release and writes nothing, also with `--confirm`.
    It needs no limit of the error lines (#12179)."""
    _configure(config, mode="plan")
    cluster = _Cluster(web)
    cluster.values["restarts_total"] = "2"

    payload = _run(cli, *options)

    assert (payload["mode"], payload["writes"], payload["result"]) == ("plan", False, "failed")
    assert cluster.writes() == []


def test_mode_off_sends_no_request(cli: Cli, web: WebFake, config: Callable[..., Any]) -> None:
    """Mode `off` sends no request, also with `--confirm` (#12179)."""
    _configure(config, mode="off")

    payload = _run(cli, "--confirm")

    assert payload["mode"] == "off"
    assert web.sent == []


@pytest.mark.usefixtures("check_on")
def test_dry_run_sends_no_request(cli: Cli, web: WebFake) -> None:
    """`--dry-run` prints the reads and the writes of a run and sends none (#12179)."""
    result = cli("roadmap", "step", "release-check", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    assert f"{_LOKI}/loki/api/v1/query" in result.output.replace("\n", "")


@pytest.mark.parametrize(
    ("settings", "named"),
    [
        ({"roadmap": {"release_check": {"mode": "on"}}}, "max_error_lines"),
        ({"service": {"repos": [_ISSUE_REPO]}}, "service.repos"),
        ({"prometheus": {}}, "prometheus.url"),
    ],
    ids=["on-with-no-limit", "no-release-repository", "no-prometheus"],
)
def test_a_missing_setting_stops_the_step(
    cli: Cli, web: WebFake, config: Callable[..., Any], settings: dict[str, Any], named: str
) -> None:
    """The step names the setting that it needs, exits 1 and sends no request (#12179)."""
    base: dict[str, Any] = {
        "service": {"repos": [_REPO]},
        "prometheus": {"url": _PROMETHEUS},
        "loki": {"url": _LOKI},
    }
    config(**{**base, **settings})

    result = cli("roadmap", "step", "release-check", "--confirm")

    assert result.exit_code == 1
    assert named in result.output.replace("\n", "")
    assert web.sent == []


@pytest.mark.usefixtures("check_on")
def test_confirm_and_dry_run_are_exclusive(cli: Cli, web: WebFake) -> None:
    """`--dry-run` with `--confirm` is an error, as in the other steps (#12179)."""
    result = cli("roadmap", "step", "release-check", "--dry-run", "--confirm")

    assert result.exit_code == 1
    assert web.sent == []


@pytest.mark.usefixtures("check_on")
def test_a_failed_read_fails_the_step(cli: Cli, web: WebFake) -> None:
    """A Prometheus that refuses the query exits 1 and writes nothing, so the Job ends `Failed` and
    the next run tries again (#12179)."""
    cluster = _Cluster(web)
    web.servers.insert(
        0,
        lambda req: (
            httpx2.Response(422, text="bad query") if str(req.url).startswith(_PROMETHEUS) else None
        ),
    )

    result = cli("roadmap", "step", "release-check", "--confirm")

    assert result.exit_code == 1
    assert "Could not check the live release" in result.output
    assert cluster.writes() == []


@pytest.mark.parametrize(
    ("option", "value"),
    [("--loki-url", "https:/example.org"), ("--prometheus-url", "https:/example.org")],
)
@pytest.mark.usefixtures("check_on")
def test_a_service_url_with_no_host_is_refused_naming_the_option(
    cli: Cli, web: WebFake, option: str, value: str
) -> None:
    """A `--loki-url` or `--prometheus-url` with no host exits 1 before any request."""
    _Cluster(web)
    result = cli("roadmap", "step", "release-check", option, value)

    assert result.exit_code == 1
    assert f"Invalid {option}" in result.output
    assert "must have http or https scheme and host" in result.output
    assert "UNEXPECTED_ERROR" not in result.output
    assert web.sent == []
