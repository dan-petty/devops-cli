"""CLI tests of `roadmap.incident.issue_repo`, the repository of the issues of cluster alerts in
`devops roadmap step incident` (#11281)."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

import httpx2
import pytest

from devops_cli.github import rate_limiter
from tests.support.fakes.github import PacedClock, github_json

if TYPE_CHECKING:
    from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]

_REPO: Final = "octocat/Hello-World"
_ISSUE_REPO: Final = "octocat/Spoon-Knife"
_AM_URL: Final = "http://alertmanager.example.com:9093"
_PROM_URL: Final = "http://prometheus.example.com:9090"
_GH_API: Final = "https://api.github.com"
_CLASS: Final = "warning:KubeJobFailed:ns=web"


@pytest.fixture(autouse=True)
def _pace_github_without_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rate_limiter, "clock", PacedClock([]))


def _settings(config: Callable[..., Any], issue_repo: str | None, **incident: Any) -> None:
    """Two managed repositories, and the incident triggers in mode `on`."""
    config(
        service={"repos": [_REPO, _ISSUE_REPO]},
        prometheus={"url": _PROM_URL},
        roadmap={
            "incident": {
                "mode": "on",
                "alertmanager_url": _AM_URL,
                "issue_repo": issue_repo,
                **incident,
            }
        },
    )


def _alert(alertname: str = "KubeJobFailed", severity: str = "warning", **labels: str) -> Any:
    now = datetime.now(UTC)
    return {
        "fingerprint": f"fp-{alertname}",
        "startsAt": (now - timedelta(minutes=45)).isoformat(),
        "endsAt": (now + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {"alertname": alertname, "severity": severity, "namespace": "web", **labels},
        "annotations": {},
    }


def _held_issue(number: int, class_key: str = _CLASS, name: str = "KubeJobFailed") -> Any:
    """An open alert issue as the incident job writes one."""
    return {
        "number": number,
        "state": "open",
        "body": (
            f"### Incident Trigger (warning_alert)\n\nLabels: {{'alertname': '{name}'}}\n\n"
            f"<!-- devops-incident-class -->\n<!-- devops-incident-class: {class_key} -->\n"
        ),
    }


@dataclass
class _GitHub:
    """The issues of each repository, and the writes that the step sends."""

    alerts: list[Any] = field(default_factory=list)
    issues: dict[str, list[Any]] = field(default_factory=lambda: defaultdict(list))
    pulls: dict[str, dict[int, str]] = field(default_factory=lambda: defaultdict(dict))
    writes: list[tuple[str, str]] = field(default_factory=list)

    def serve(self, req: httpx2.Request) -> httpx2.Response | None:
        url = str(req.url).split("?", 1)[0]
        if url.startswith(_AM_URL):
            return github_json(self.alerts if url.endswith("/alerts") else [])
        if url == f"{_PROM_URL}/api/v1/query":
            return github_json(self._series(str(req.url.params.get("query"))))
        path = url.removeprefix(_GH_API)
        if req.method != "GET":
            self.writes.append((req.method, path))
            return self._write(req, path)
        if path == "/search/issues":
            return github_json(self._search(str(req.url.params.get("q"))))
        owner, repo, rest = path.removeprefix("/repos/").split("/", 2)
        if rest.startswith("pulls/"):
            number = int(rest.split("/")[1])
            return github_json({"state": "open", "body": self.pulls[f"{owner}/{repo}"][number]})
        return github_json([])

    def _write(self, req: httpx2.Request, path: str) -> httpx2.Response:
        if req.method == "POST" and path.endswith("/issues"):
            repo = path.removeprefix("/repos/").removesuffix("/issues")
            payload = json.loads(req.content)
            self.issues[repo].append({"number": 900, "state": "open", "body": payload["body"]})
            return github_json({"number": 900}, status=201)
        return github_json({"id": 1}, status=201)

    def _search(self, query: str) -> dict[str, Any]:
        repo = next(word for word in query.split() if word.startswith("repo:")).split(":", 1)[1]
        items = (
            [
                {"number": number, "pull_request": {}, "title": "x", "state": "open"}
                for number in self.pulls[repo]
            ]
            if "is:open" in query
            else self.issues[repo]
        )
        return {"total_count": len(items), "incomplete_results": False, "items": items}

    def _series(self, query: str) -> dict[str, Any]:
        """`Watchdog` and each alert that fires have a series, and each other alert was quiet for
        24 hours."""
        firing = ["Watchdog", *(alert["labels"]["alertname"] for alert in self.alerts)]
        found = any(f'"{name}"' in query for name in firing)
        result = [{"metric": {}, "value": [time.time(), "1"]}] if found else []
        return {"status": "success", "data": {"resultType": "vector", "result": result}}


@pytest.fixture
def github(web: WebFake) -> _GitHub:
    limiter = rate_limiter.get_github_rate_limiter()
    for resource in ("core", "search"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=time.time() + 600.0)
    fake = _GitHub()
    web.serve(fake.serve)
    return fake


def _run(cli: Cli, *args: str) -> dict[str, Any]:
    result = cli("roadmap", "step", "incident", "--confirm", *args)
    assert result.exit_code == 0, result.output
    payload: dict[str, Any] = json.loads(result.stdout)
    return payload


def _ref(number: int, repo: str = _ISSUE_REPO) -> str:
    return f"{repo}#{number}"


def test_a_cluster_alert_opens_its_issue_in_the_issue_repository(
    cli: Cli, config: Callable[..., Any], web: WebFake, github: _GitHub
) -> None:
    """The issue opens in `issue_repo`, in any letter case, and the releases of its timeline come
    from the first repository of `service.repos`. The next run opens no second issue."""
    _settings(config, _ISSUE_REPO.upper())
    github.alerts = [_alert()]

    assert _run(cli)["opened"] == [_ref(900)]
    assert _run(cli)["opened"] == []

    assert github.writes == [("POST", f"/repos/{_ISSUE_REPO}/issues")]
    releases = {str(req.url).split("?")[0] for req in web.recorded if "/releases" in str(req.url)}
    assert releases == {f"{_GH_API}/repos/{_REPO}/releases"}


def test_without_the_setting_the_step_sends_nothing_to_another_repository(
    cli: Cli, config: Callable[..., Any], web: WebFake, github: _GitHub
) -> None:
    """The default keeps the issues in the first repository, with the plain issue number."""
    _settings(config, None)
    github.alerts = [_alert()]

    assert _run(cli)["opened"] == [900]
    assert github.writes == [("POST", f"/repos/{_REPO}/issues")]
    assert [req.url for req in web.recorded if _ISSUE_REPO in str(req.url)] == []


def test_an_alert_with_an_open_issue_in_the_first_repository_opens_no_second_one(
    cli: Cli, config: Callable[..., Any], github: _GitHub
) -> None:
    """The issue that opened before the setting keeps its alert: a new object of the alert gets
    its comment there, and a critical alert its episode comment."""
    _settings(config, _ISSUE_REPO)
    github.alerts = [_alert(job_name="nightly"), _alert("StoreDown", "critical")]
    github.issues[_REPO] = [
        _held_issue(7),
        _held_issue(8, "alert:StoreDown:cluster", "StoreDown"),
    ]

    result = _run(cli)

    assert (result["opened"], sorted(result["commented"])) == ([], [7, 8])
    assert sorted(path for _, path in github.writes if "/issues" in path) == [
        f"/repos/{_REPO}/issues/7/comments",
        f"/repos/{_REPO}/issues/8/comments",
    ]


def test_an_open_issue_in_the_issue_repository_goes_before_the_first_repository(
    cli: Cli, config: Callable[..., Any], github: _GitHub
) -> None:
    """After a transfer, the search of the old repository can still list the issue for a time."""
    _settings(config, _ISSUE_REPO)
    github.alerts = [_alert(job_name="nightly")]
    github.issues[_REPO] = [_held_issue(7)]
    github.issues[_ISSUE_REPO] = [_held_issue(3)]

    assert _run(cli)["commented"] == [_ref(3)]


def test_a_ci_job_time_alert_stays_in_the_first_repository(
    cli: Cli, config: Callable[..., Any], github: _GitHub
) -> None:
    """The stage job reads the CI run times of the repository that holds the issue."""
    _settings(config, _ISSUE_REPO)
    github.alerts = [_alert("CIJobTimeOverBudget", ci_workflow="CI", ci_job="t", ci_branch="main")]

    assert _run(cli)["opened"] == [900]
    assert github.writes == [("POST", f"/repos/{_REPO}/issues")]


def test_a_quiet_alert_closes_its_issue_in_each_of_the_two_repositories(
    cli: Cli, config: Callable[..., Any], github: _GitHub
) -> None:
    _settings(config, _ISSUE_REPO)
    github.issues[_REPO] = [_held_issue(7)]
    github.issues[_ISSUE_REPO] = [_held_issue(3)]

    assert _run(cli)["closed"] == [_ref(3), 7]
    assert [path for method, path in github.writes if method == "PATCH"] == [
        f"/repos/{_ISSUE_REPO}/issues/3",
        f"/repos/{_REPO}/issues/7",
    ]


@pytest.mark.parametrize(
    ("pull_repo", "reference", "closed"),
    [
        (_REPO, f"Closes {_ISSUE_REPO}#3", []),
        (_ISSUE_REPO, "Closes #3", []),
        (_REPO, "Closes #3", [_ref(3)]),
    ],
    ids=["other repository", "own repository", "issue 3 of the other repository"],
)
def test_an_open_pull_request_of_each_repository_keeps_the_issue_open(
    cli: Cli,
    config: Callable[..., Any],
    github: _GitHub,
    pull_repo: str,
    reference: str,
    closed: list[str],
) -> None:
    """The fix of an alert can be a change of the product, so its pull request is in the first
    repository and names the issue as `owner/name#N`."""
    _settings(config, _ISSUE_REPO)
    github.issues[_ISSUE_REPO] = [_held_issue(3)]
    github.pulls[pull_repo] = {50: reference}

    assert _run(cli)["closed"] == closed


def test_the_step_refuses_a_repository_that_the_service_does_not_manage(
    cli: Cli, config: Callable[..., Any], web: WebFake, github: _GitHub
) -> None:
    _settings(config, "octocat/not-managed")
    github.alerts = [_alert()]

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 1
    assert "roadmap.incident.issue_repo" in result.output
    assert "octocat/not-managed" in result.output
    assert "service.repos" in result.output
    assert web.sent == []


def test_the_repo_option_goes_before_the_setting(
    cli: Cli, config: Callable[..., Any], github: _GitHub
) -> None:
    _settings(config, _ISSUE_REPO)
    github.alerts = [_alert()]

    assert _run(cli, "--repo", _REPO)["opened"] == [900]
    assert github.writes == [("POST", f"/repos/{_REPO}/issues")]


def test_the_dry_run_names_the_requests_to_each_repository(
    cli: Cli, config: Callable[..., Any], web: WebFake
) -> None:
    _settings(config, _ISSUE_REPO, commander="octocat")

    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    for path in (
        f"/repos/{_REPO}/releases",
        f"/repos/{_ISSUE_REPO}/assignees/octocat",
        f"new incident issue in {_ISSUE_REPO}",
        f"incident issues of {_REPO}",
        f"incident issues of {_ISSUE_REPO}",
    ):
        assert path in result.output


@pytest.mark.parametrize("value", ["octocat", "octocat/", "octocat/a/b", "../x", ""])
def test_the_setting_refuses_a_value_that_is_no_repository(value: str) -> None:
    from devops_cli.config.settings import RoadmapIncidentConfig

    with pytest.raises(ValueError, match=r"roadmap\.incident\.issue_repo"):
        RoadmapIncidentConfig(issue_repo=value)
