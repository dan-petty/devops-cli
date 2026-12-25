"""CLI tests of `devops roadmap step incident`, the step that CronJob `roadmap-incident` runs
outside the rounds of the Service (#9469, ADR 0069)."""

from __future__ import annotations

import json
import socket
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import httpx2
import pytest

from devops_cli.github import rate_limiter
from tests.support.fakes.github import PacedClock, github_json
from tests.support.fakes.valkey import valkey_client_on

if TYPE_CHECKING:
    from fakeredis import FakeServer

    from tests.support.fakes.http import WebFake

pytestmark = pytest.mark.usefixtures("keyring_store")

Cli = Callable[..., Any]

_REPO = "octocat/Hello-World"
_SECOND_REPO = "octocat/Spoon-Knife"
_AM_URL = "http://alertmanager.example.com:9093"
_GH_API = "https://api.github.com"
_ISSUE_NUMBER = 900
# The read bound of the test of a silent Alertmanager, so that the test ends at once.
_SHORT_READ_SECONDS: Final = 0.05


@pytest.fixture(autouse=True)
def _pace_github_without_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rate_limiter, "clock", PacedClock([]))


@pytest.fixture
def incident_on(config: Callable[..., Any]) -> None:
    """Two repositories in `service.repos`, and the incident triggers in mode `on`."""
    config(
        service={"repos": [_REPO, _SECOND_REPO]},
        roadmap={"incident": {"mode": "on", "alertmanager_url": _AM_URL}},
    )


@pytest.fixture
def store_commands(valkey_server: FakeServer) -> Iterator[list[tuple[Any, ...]]]:
    """`valkey-roadmap` as in the outage of #9469: a store that holds no `roadmap:v1:sentinel`,
    installed as the tier of the roadmap state of the process. The list records each command that
    a client of the tier sends."""
    from devops_cli.valkey.cache import (
        ValkeyCacheTier,
        install_roadmap_state_tier,
        reset_roadmap_state_tier,
    )

    commands: list[tuple[Any, ...]] = []
    client = valkey_client_on(valkey_server, after_command=commands.append)
    install_roadmap_state_tier(ValkeyCacheTier(client))
    try:
        yield commands
    finally:
        reset_roadmap_state_tier()
        client.close()


def _critical_alert() -> dict[str, Any]:
    """The alert of the outage of #9469: critical, and active for 45 minutes."""
    now = datetime.now(UTC)
    return {
        "fingerprint": "fp-sentinel",
        "startsAt": (now - timedelta(minutes=45)).isoformat(),
        "endsAt": (now + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {
            "alertname": "ValkeyRoadmapSentinelMissing",
            "severity": "critical",
            "namespace": "devops",
        },
        "annotations": {},
    }


def _ci_alert() -> dict[str, Any]:
    """A `CIJobTimeOverBudget` alert, which files a P0 issue at once."""
    now = datetime.now(UTC)
    return {
        "fingerprint": "fp-ci",
        "startsAt": (now - timedelta(minutes=15)).isoformat(),
        "endsAt": (now + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {
            "alertname": "CIJobTimeOverBudget",
            "severity": "warning",
            "ci_workflow": "CI Quality Gate",
            "ci_job": "test-shard-1",
            "ci_branch": "main",
        },
        "annotations": {"mean_seconds": "410", "limit_seconds": "360"},
    }


def _serve(web: WebFake, alerts: list[dict[str, Any]]) -> None:
    """Alertmanager with `alerts` and no silence, and GitHub with no open incident issue."""
    limiter = rate_limiter.get_github_rate_limiter()
    for resource in ("core", "search"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=time.time() + 600.0)

    def _route(req: httpx2.Request) -> httpx2.Response | None:
        url = str(req.url).split("?", 1)[0]
        answers: dict[tuple[str, str], tuple[int, Any]] = {
            ("GET", f"{_AM_URL}/api/v2/alerts"): (200, alerts),
            ("GET", f"{_AM_URL}/api/v2/silences"): (200, []),
            ("GET", f"{_GH_API}/search/issues"): (
                200,
                {"total_count": 0, "incomplete_results": False, "items": []},
            ),
            ("GET", f"{_GH_API}/repos/{_REPO}/releases"): (200, []),
            ("POST", f"{_GH_API}/repos/{_REPO}/issues"): (201, {"number": _ISSUE_NUMBER}),
        }
        answer = answers.get((req.method, url))
        return None if answer is None else github_json(answer[1], status=answer[0])

    web.serve(_route)


def _issue_posts(web: WebFake) -> list[str]:
    return [
        str(req.url) for req in web.recorded if req.method == "POST" and req.url.endswith("/issues")
    ]


@pytest.mark.usefixtures("incident_on")
def test_step_opens_the_issue_while_the_store_has_no_sentinel(
    cli: Cli,
    web: WebFake,
    store_commands: list[tuple[Any, ...]],
) -> None:
    """With `valkey-roadmap` that holds no sentinel, as in the outage of #9469, the step still
    opens the incident issue of a critical alert. It sends no command to the store and installs
    no shared request window, so a fail-closed store cannot stop it (ADR 0069)."""
    _serve(web, [_critical_alert()])

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 0, result.output
    assert _issue_posts(web) == [f"{_GH_API}/repos/{_REPO}/issues"]
    assert json.loads(result.stdout)["opened"] == [_ISSUE_NUMBER]
    assert store_commands == []
    assert rate_limiter._request_gate is None


@pytest.mark.usefixtures("incident_on")
def test_step_files_ci_alert_only_in_first_repo(cli: Cli, web: WebFake) -> None:
    """The cluster alerts go to the first repository of `service.repos`, and the step sends no
    request for any other repository (#9469)."""
    _serve(web, [_ci_alert()])

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 0, result.output
    assert _issue_posts(web) == [f"{_GH_API}/repos/{_REPO}/issues"]
    assert [str(req.url) for req in web.recorded if _SECOND_REPO in str(req.url)] == []


@pytest.mark.usefixtures("incident_on")
def test_step_with_no_signal_sends_no_github_request(cli: Cli, web: WebFake) -> None:
    """A run with no signal reads Alertmanager two times and sends no GitHub request, so the load
    of the step on the GitHub budget is 0 while no trigger fires (ADR 0069)."""
    _serve(web, [])

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 0, result.output
    assert [str(req.url).split("?", 1)[0] for req in web.recorded] == [
        f"{_AM_URL}/api/v2/alerts",
        f"{_AM_URL}/api/v2/silences",
    ]
    assert json.loads(result.stdout)["signals"] == []


@pytest.mark.usefixtures("incident_on")
def test_step_without_confirm_writes_nothing(cli: Cli, web: WebFake) -> None:
    """In mode `on`, only `--confirm` lets the step write: without it, the step prints the signal
    and sends no write (#9469)."""
    _serve(web, [_critical_alert()])

    result = cli("roadmap", "step", "incident")

    assert result.exit_code == 0, result.output
    assert [req for req in web.recorded if req.method != "GET"] == []
    payload = json.loads(result.stdout)
    assert (payload["mode"], payload["writes"]) == ("on", False)
    assert payload["signals"] == ["alert:ValkeyRoadmapSentinelMissing:cluster"]


def test_step_mode_off_sends_no_request(cli: Cli, web: WebFake, config: Callable[..., Any]) -> None:
    """Mode `off` sends no request, also with `--confirm` (#9469)."""
    config(
        service={"repos": [_REPO]},
        roadmap={"incident": {"mode": "off", "alertmanager_url": _AM_URL}},
    )

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    assert json.loads(result.stdout)["mode"] == "off"


@pytest.mark.usefixtures("incident_on")
def test_step_dry_run_sends_no_request(cli: Cli, web: WebFake) -> None:
    """`--dry-run` prints the requests that a run sends and sends none (#9469)."""
    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    assert f"{_AM_URL}/api/v2/alerts" in result.output
    assert f"/repos/{_REPO}/issues" in result.output


def test_step_dry_run_names_the_assignee_check_of_the_commander(
    cli: Cli, web: WebFake, config: Callable[..., Any]
) -> None:
    """With `roadmap.incident.commander` set, `--dry-run` also names the assignee check that a new
    incident issue sends first, and sends no request (#9469)."""
    config(
        service={"repos": [_REPO]},
        roadmap={"incident": {"mode": "on", "alertmanager_url": _AM_URL, "commander": "octocat"}},
    )

    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    assert f"/repos/{_REPO}/assignees/octocat" in result.output


def test_step_dry_run_names_the_assignee_write_on_an_open_issue_with_no_assignee(
    cli: Cli, web: WebFake, config: Callable[..., Any]
) -> None:
    """With `roadmap.incident.commander` set in mode `on`, `--dry-run` names the assignee check
    and the assignee write that a run sends to an open incident issue with no assignee, each with
    its condition, and sends no request (#9613)."""
    config(
        service={"repos": [_REPO]},
        roadmap={"incident": {"mode": "on", "alertmanager_url": _AM_URL, "commander": "octocat"}},
    )

    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    (check,) = [line for line in result.output.splitlines() if "/assignees/octocat" in line]
    (write,) = [line for line in result.output.splitlines() if "/<number>/assignees" in line]
    assert ("the open issue has no assignee" in check, f"/repos/{_REPO}/assignees" in check) == (
        True,
        True,
    )
    assert (
        "the open issue has no assignee, and GitHub can assign the commander" in write,
        write.strip().startswith(f"POST 'https://api.github.com/repos/{_REPO}/issues/"),
    ) == (True, True)


@pytest.mark.usefixtures("incident_on")
def test_step_dry_run_names_no_assignee_write_without_a_commander(cli: Cli, web: WebFake) -> None:
    """With no `roadmap.incident.commander`, `--dry-run` in mode `on` names no assignee check and
    no assignee write (#9613)."""
    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    assert f"/repos/{_REPO}/issues" in result.output
    assert "/assignees" not in result.output


def test_step_dry_run_in_mode_plan_gives_the_confirm_condition_and_no_write(
    cli: Cli, web: WebFake, config: Callable[..., Any]
) -> None:
    """A run in mode `plan`, or a run without `--confirm`, returns before the GitHub reads of a
    signal, and `--confirm` adds no write in mode `plan`. So `--dry-run` gives these reads the
    condition `--confirm` in mode `on`, and lists no write (#9469)."""
    config(
        service={"repos": [_REPO]},
        roadmap={"incident": {"mode": "plan", "alertmanager_url": _AM_URL}},
    )

    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    releases = [line for line in result.output.splitlines() if f"/repos/{_REPO}/releases" in line]
    assert len(releases) == 1, result.output
    assert "`--confirm` in mode `on`" in releases[0]
    assert f"new incident issue in {_REPO}" not in result.output


@pytest.mark.usefixtures("incident_on")
def test_step_exits_1_when_alertmanager_does_not_answer(
    cli: Cli, config: Callable[..., Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An Alertmanager that takes the connection and sends no answer stops the step at the read
    bound of the step, here made short. The step prints one error line and exits 1, so the read
    ends before `activeDeadlineSeconds` of the CronJob kills the pod with no diagnostic (#9469)."""
    from devops_cli.roadmap import incident as incident_mod

    monkeypatch.setattr(
        incident_mod, "CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS", _SHORT_READ_SECONDS
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        config(
            service={"repos": [_REPO]},
            roadmap={"incident": {"mode": "on", "alertmanager_url": f"http://127.0.0.1:{port}"}},
        )

        result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 1
    assert "Could not evaluate the incident triggers" in result.output
    assert "timed out" in result.output
    assert "Traceback" not in result.output


@pytest.mark.usefixtures("incident_on")
def test_step_refuses_dry_run_and_confirm(cli: Cli, web: WebFake) -> None:
    """`--dry-run` and `--confirm` together exit 1 with no request (#9469)."""
    result = cli("roadmap", "step", "incident", "--dry-run", "--confirm")

    assert result.exit_code == 1
    assert web.sent == []


@pytest.mark.usefixtures("incident_on")
def test_step_exits_1_when_alertmanager_refuses(
    cli: Cli, web: WebFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refused Alertmanager read prints one error line and exits 1, so the Job of the CronJob
    ends `Failed` and `KubeJobFailed` fires (#9469)."""
    from devops_cli.roadmap import incident as incident_mod

    def _refuse(_url: str, **_: Any) -> Any:
        raise httpx2.ConnectError("Connection refused")

    monkeypatch.setattr(incident_mod, "fetch_alertmanager_state", _refuse)

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 1
    assert "Connection refused" in result.output
    assert "Traceback" not in result.output
    assert web.sent == []


@pytest.mark.usefixtures("incident_on")
def test_step_evaluates_no_repository_trigger(cli: Cli, monkeypatch: pytest.MonkeyPatch) -> None:
    """The step evaluates the Alertmanager triggers only: the row `incident` of the Service keeps
    the required-check, revert-commit and SLO-budget triggers of each repository (#9469)."""
    from devops_cli.roadmap.incident import IncidentRunResult
    from devops_cli.roadmap.steps import incident as step_mod

    calls: list[dict[str, Any]] = []

    def _record(repo: str, *, config: Any, **kwargs: Any) -> IncidentRunResult:
        calls.append({"repo": repo, "mode": config.mode, **kwargs})
        return IncidentRunResult(mode=config.mode)

    monkeypatch.setattr(step_mod, "run_incident_job", _record)

    result = cli("roadmap", "step", "incident", "--confirm", "--repo", _SECOND_REPO)

    assert result.exit_code == 0, result.output
    assert [(call["repo"], call["mode"]) for call in calls] == [(_SECOND_REPO, "on")]
    assert (calls[0]["include_repo_triggers"], calls[0]["include_slo_triggers"]) == (False, False)


def test_step_without_repo_or_service_repos_exits_1(
    cli: Cli, web: WebFake, config: Callable[..., Any]
) -> None:
    """With no `--repo` and no `service.repos`, the step names `--repo` and exits 1: the pod of
    the CronJob has no checkout to read a remote from (#9469)."""
    config(service={"repos": []}, roadmap={"incident": {"mode": "on", "alertmanager_url": _AM_URL}})

    result = cli("roadmap", "step", "incident", "--confirm")

    assert result.exit_code == 1
    assert "--repo" in result.output
    assert web.sent == []


def test_step_files_warning_ticket_with_runbook_labels_no_assignee_and_no_repeat_comment(
    cli: Cli,
    web: WebFake,
    config: Callable[..., Any],
) -> None:
    """Warning alerts file one P2 ticket in `service.repos[0]` with no assignee, no request to
    other watched repositories, and no repeat comment while open (#8872)."""
    config(
        service={"repos": [_REPO, _SECOND_REPO]},
        roadmap={
            "incident": {
                "mode": "on",
                "alertmanager_url": _AM_URL,
                "commander": "dan-petty",
            }
        },
    )
    now = datetime.now(UTC)
    warning_alert = {
        "fingerprint": "fp-warn-high-latency",
        "startsAt": (now - timedelta(minutes=20)).isoformat(),
        "endsAt": (now + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {
            "alertname": "HighLatency",
            "severity": "warning",
            "namespace": "web",
            "node": "node-3",
        },
        "annotations": {
            "summary": "p95 latency above 500ms",
            "description": "Web tier p95 latency exceeded 500ms for 20 minutes.",
            "runbook_url": "https://example.com/runbooks/high-latency",
        },
    }
    limiter = rate_limiter.get_github_rate_limiter()
    for resource in ("core", "search"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=time.time() + 600.0)

    opened_items: list[dict[str, Any]] = []

    def _route(req: httpx2.Request) -> httpx2.Response | None:
        url = str(req.url).split("?", 1)[0]
        if (req.method, url) == ("GET", f"{_AM_URL}/api/v2/alerts"):
            return github_json([warning_alert], status=200)
        if (req.method, url) == ("GET", f"{_AM_URL}/api/v2/silences"):
            return github_json([], status=200)
        if (req.method, url) == ("GET", f"{_GH_API}/search/issues"):
            return github_json(
                {
                    "total_count": len(opened_items),
                    "incomplete_results": False,
                    "items": opened_items,
                },
                status=200,
            )
        if (req.method, url) == ("GET", f"{_GH_API}/repos/{_REPO}/releases"):
            return github_json([], status=200)
        if (req.method, url) == ("POST", f"{_GH_API}/repos/{_REPO}/issues"):
            payload = json.loads(req.content.decode("utf-8") or "{}")
            opened_items.append({"number": _ISSUE_NUMBER, "state": "open", **payload})
            return github_json({"number": _ISSUE_NUMBER}, status=201)
        return None

    web.serve(_route)

    first = cli("roadmap", "step", "incident", "--confirm")
    assert first.exit_code == 0, first.output
    assert json.loads(first.stdout)["opened"] == [_ISSUE_NUMBER]

    second = cli("roadmap", "step", "incident", "--confirm")
    assert second.exit_code == 0, second.output
    assert json.loads(second.stdout)["opened"] == []
    assert json.loads(second.stdout)["commented"] == []

    issue_posts = [
        req for req in web.recorded if req.method == "POST" and req.url.endswith("/issues")
    ]
    comment_posts = [req for req in web.recorded if req.method == "POST" and "/comments" in req.url]
    assert len(issue_posts) == 1
    assert comment_posts == []
    assert not any(_SECOND_REPO in req.url for req in web.recorded)
    assert not any("/assignees" in req.url for req in web.recorded)

    posted = issue_posts[0].json
    assert posted["labels"] == ["type/bug", "scope/monitoring", "status/new", "priority/p2-medium"]
    assert "priority/p0-critical" not in posted["labels"]
    assert "assignees" not in posted
    assert "HighLatency" in posted["title"]
    body = posted["body"]
    assert "<!-- devops-incident-class: warning:HighLatency:ns=web:node=node-3 -->" in body
    assert "HighLatency" in body
    assert "p95 latency above 500ms" in body
    assert "Web tier p95 latency exceeded 500ms for 20 minutes." in body
    assert "https://example.com/runbooks/high-latency" in body


# The Sloth page alerts (#10320). Their guard reads the events of the SLO window from Prometheus.
_PROM_URL: Final = "http://prometheus.example.com:9090"
_SLO_SPEC: Final = """\
version: "prometheus/v1"
service: roadmap-service
slos:
  - name: rounds
    objective: 99
    description: A row run of a repository that ends well.
    sli:
      events:
        error_query: sum by (repo, row) (increase(runs_total{result="error"}[{{.window}}]))
        total_query: sum by (repo, row) (increase(runs_total[{{.window}}]))
"""
_QUEUE_SPEC: Final = """\
version: "prometheus/v1"
service: roadmap-service
slos:
  - name: queue
    objective: 99
    description: An item of the queue that ends well.
    sli:
      events:
        error_query: sum by (repo, row) (increase(queue_total{result="error"}[{{.window}}]))
        total_query: sum by (repo, row) (increase(queue_total[{{.window}}]))
"""
_SLOTH_ISSUE_TITLE: Final = "fix(monitoring): incident on SLO roadmap-service/rounds, trigger 1"


@pytest.fixture
def slo_dir(tmp_path: Path) -> str:
    """A folder with two Sloth specs that group their events by `repo` and `row`."""
    (tmp_path / "roadmap-service-rounds.yaml").write_text(_SLO_SPEC, encoding="utf-8")
    (tmp_path / "roadmap-service-queue.yaml").write_text(_QUEUE_SPEC, encoding="utf-8")
    return str(tmp_path)


@pytest.fixture
def sloth_on(config: Callable[..., Any]) -> None:
    """The incident triggers in mode `on`, with a Prometheus to read."""
    config(
        service={"repos": [_REPO]},
        prometheus={"url": _PROM_URL},
        roadmap={"incident": {"mode": "on", "alertmanager_url": _AM_URL}},
    )


def _sloth_alert(
    *,
    severity: str = "page",
    minutes: int = 90,
    slo: str = "rounds",
    repo: str = _REPO,
    row: str = "onboard",
) -> dict[str, Any]:
    """An alert as Sloth renders it: `sloth_*` labels, and no `severity` label."""
    now = datetime.now(UTC)
    return {
        "fingerprint": f"fp-sloth-{severity}-{slo}-{row}",
        "startsAt": (now - timedelta(minutes=minutes)).isoformat(),
        "endsAt": (now + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {
            "alertname": "RoadmapServiceRounds",
            "sloth_id": f"roadmap-service-{slo}",
            "sloth_service": "roadmap-service",
            "sloth_slo": slo,
            "sloth_severity": severity,
            "repo": repo,
            "row": row,
        },
        "annotations": {},
    }


def _serve_slo(
    web: WebFake,
    alerts: list[dict[str, Any]],
    *,
    events: float = 0.0,
    failed: float = 5,
    status: int = 200,
    refused_metric: str = "",
    private: bool = False,
) -> None:
    """Alertmanager and GitHub as `_serve` gives them, with the visibility of the repository of
    the first alert. Prometheus gives the row of that alert `events` events and `failed` failed
    events, and another row 500 of each. It answers `status`, and 400 to a query of
    `refused_metric`."""
    _serve(web, alerts)
    github_and_alertmanager = web.servers.pop()
    repo = alerts[0]["labels"].get("repo", _REPO)

    def _vector(value: float) -> dict[str, Any]:
        result = [
            {"metric": {"repo": repo, "row": row}, "value": [time.time(), str(count)]}
            for row, count in (("onboard", value), ("stage", 500))
        ]
        return {"status": "success", "data": {"resultType": "vector", "result": result}}

    def _route(req: httpx2.Request) -> httpx2.Response | None:
        url = str(req.url).split("?", 1)[0]
        if url == f"{_PROM_URL}/api/v1/query":
            query = req.url.params["query"]
            refused = bool(refused_metric) and refused_metric in query
            value = failed if 'result="error"' in query else events
            return github_json(_vector(value), status=400 if refused else status)
        if (req.method, url) == ("GET", f"{_GH_API}/repos/{repo}"):
            return github_json({"full_name": repo, "private": private}, status=200)
        return github_and_alertmanager(req)

    web.serve(_route)


def _prometheus_queries(web: WebFake) -> list[str]:
    """The queries of the SLO event counts: the `Watchdog` read of the close of quiet alert issues
    (#10577) is no part of them."""
    queries = [req.url.params["query"] for req in web.sent if str(req.url).startswith(_PROM_URL)]
    return [query for query in queries if "ALERTS" not in query]


@pytest.mark.usefixtures("sloth_on")
def test_step_files_one_incident_for_a_sloth_page_alert_with_enough_events(
    cli: Cli, web: WebFake, slo_dir: str
) -> None:
    """A Sloth page alert whose series holds `min_events` (20) events in the 28-day window files
    one incident issue of trigger 1 (#10320)."""
    _serve_slo(web, [_sloth_alert()], events=20)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 0, result.output
    assert _prometheus_queries(web) == [
        "sum by (repo, row) (increase(runs_total[28d] anchored))",
        'sum by (repo, row) (increase(runs_total{result="error"}[3600s] anchored))',
    ]
    posts = [req.json for req in web.recorded if req.method == "POST"]
    assert [post["title"] for post in posts] == [_SLOTH_ISSUE_TITLE]
    assert "20 events" in posts[0]["body"]


@pytest.mark.usefixtures("sloth_on")
def test_step_files_nothing_for_a_single_failed_event(cli: Cli, web: WebFake, slo_dir: str) -> None:
    """A series with one event files no incident, also when another series of the SLO holds many
    events (#10320)."""
    _serve_slo(web, [_sloth_alert()], events=1)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 0, result.output
    assert len(_prometheus_queries(web)) == 1
    assert json.loads(result.stdout)["signals"] == []
    assert _issue_posts(web) == []


@pytest.mark.parametrize(
    "alert",
    [_sloth_alert(minutes=30), _sloth_alert(severity="ticket")],
    ids=["page-younger-than-one-hour", "ticket"],
)
@pytest.mark.usefixtures("sloth_on")
def test_step_reads_no_events_for_a_sloth_alert_that_is_no_trigger(
    cli: Cli, web: WebFake, slo_dir: str, alert: dict[str, Any]
) -> None:
    """A page alert that fired for less than `burn_rate_hours`, and a ticket alert, file nothing
    and read no events (#10320)."""
    _serve_slo(web, [alert], events=500)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 0, result.output
    assert _prometheus_queries(web) == []
    assert _issue_posts(web) == []


@pytest.mark.parametrize(
    ("alert", "status", "error"),
    [
        (_sloth_alert(), 400, "Prometheus"),
        (_sloth_alert(slo="unknown"), 200, "roadmap-service-unknown"),
    ],
    ids=["prometheus-refuses", "no-spec"],
)
@pytest.mark.usefixtures("sloth_on")
def test_step_files_the_other_signals_and_fails_when_it_cannot_count_the_events(
    cli: Cli, web: WebFake, slo_dir: str, alert: dict[str, Any], status: int, error: str
) -> None:
    """A page alert whose events the step cannot count files nothing and fails the run, after the
    step filed the incident of each other signal (#10320)."""
    _serve_slo(web, [alert, _critical_alert()], events=500, status=status)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 1
    assert error in result.output
    assert "Traceback" not in result.output
    titles = [req.json["title"] for req in web.recorded if req.method == "POST"]
    assert titles == ["fix(k8s): incident on alert ValkeyRoadmapSentinelMissing"]


@pytest.mark.usefixtures("sloth_on")
def test_step_files_the_sloth_alerts_that_it_can_count_after_a_failed_count(
    cli: Cli, web: WebFake, slo_dir: str
) -> None:
    """A refused count of one SLO leaves its alerts unfiled, and each later alert is still judged.
    The step reads the refused count one time for its two alerts (#10320)."""
    alerts = [_sloth_alert(), _sloth_alert(row="stage"), _sloth_alert(slo="queue")]
    _serve_slo(web, alerts, events=500, refused_metric="runs_total")

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 1
    assert "Prometheus" in result.output
    titles = [req.json["title"] for req in web.recorded if req.method == "POST"]
    assert titles == ["fix(monitoring): incident on SLO roadmap-service/queue, trigger 1"]
    assert len([query for query in _prometheus_queries(web) if "runs_total" in query]) == 1


@pytest.mark.parametrize("failed", [1, 1.04], ids=["one", "one-as-increase-extrapolates-it"])
@pytest.mark.usefixtures("sloth_on")
def test_step_files_nothing_when_one_event_failed_in_the_last_hour(
    cli: Cli, web: WebFake, slo_dir: str, failed: float
) -> None:
    """One failed event in `burn_rate_hours` files nothing, also when the SLO window holds many
    events (#10320)."""
    _serve_slo(web, [_sloth_alert()], events=500, failed=failed)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 0, result.output
    assert _issue_posts(web) == []


@pytest.mark.parametrize(
    ("private", "named"), [(False, True), (True, False)], ids=["public", "private"]
)
@pytest.mark.usefixtures("sloth_on")
def test_step_names_only_a_public_repository_of_a_sloth_alert(
    cli: Cli, web: WebFake, slo_dir: str, private: bool, named: bool
) -> None:
    """The incident names the repository of the failed series when GitHub says that it is public.
    The issue is public text, so a private repository keeps its name out (#10320)."""
    _serve_slo(web, [_sloth_alert(repo=_SECOND_REPO)], events=500, private=private)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 0, result.output
    (body,) = [req.json["body"] for req in web.recorded if req.method == "POST"]
    assert (_SECOND_REPO in body, "a repository that is not public" in body) == (named, not named)


@pytest.mark.usefixtures("sloth_on")
def test_step_files_the_alert_whose_repo_label_is_no_repository_name(
    cli: Cli, web: WebFake, slo_dir: str
) -> None:
    """A metric gives the `repo` label `other` for a value that is no repository. The alert still
    files, as of a repository that is not public, and the step reads no repository (#10343)."""
    _serve_slo(web, [_sloth_alert(repo="other")], events=500)

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 0, result.output
    (body,) = [req.json["body"] for req in web.recorded if req.method == "POST"]
    assert "a repository that is not public" in body
    assert [str(req.url) for req in web.recorded if str(req.url).endswith("/repos/other")] == []


def test_step_fails_for_a_sloth_page_alert_without_a_prometheus_url(
    cli: Cli, web: WebFake, config: Callable[..., Any], slo_dir: str
) -> None:
    """With no `prometheus.url`, a page alert cannot pass the guard, and the run fails with the
    name of the setting (#10320)."""
    config(
        service={"repos": [_REPO]},
        roadmap={"incident": {"mode": "on", "alertmanager_url": _AM_URL}},
    )
    _serve(web, [_sloth_alert()])

    result = cli("roadmap", "step", "incident", "--confirm", "--slo-dir", slo_dir)

    assert result.exit_code == 1
    assert "prometheus.url" in result.output
    assert _issue_posts(web) == []


@pytest.mark.usefixtures("sloth_on")
def test_step_dry_run_names_the_events_read_of_a_page_alert(cli: Cli, web: WebFake) -> None:
    """`--dry-run` names the Prometheus read of the events, and sends no request (#10320)."""
    result = cli("roadmap", "step", "incident", "--dry-run")

    assert result.exit_code == 0, result.output
    assert web.sent == []
    assert f"{_PROM_URL}/api/v1/query" in result.output
