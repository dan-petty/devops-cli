"""Tests for the SRE incident detection job and Alertmanager/SLO/GitHub triggers (#5477)."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import httpx2
import pytest

from devops_cli.github import rate_limiter
from devops_cli.github.rate_limiter import get_github_rate_limiter
from tests.support.fakes.github import PacedClock, github_json
from tests.support.fakes.process import ProcessAnswer
from tests.support.gh_process import gh_argv, mentions


@pytest.fixture(autouse=True)
def _pace_github_without_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rate_limiter, "clock", PacedClock([]))


if TYPE_CHECKING:
    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.http import WebFake
    from tests.support.fakes.process import ProcessFake


_REPO = "octocat/Hello-World"
_SECOND_REPO = "octocat/Spoon-Knife"
_ENV_REPO = "octocat/homelab"
_AM_URL = "http://alertmanager.example.com:9093"
_GH_API = "https://api.github.com"


def _now() -> datetime:
    return datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)


def _alert(
    *,
    alertname: str = "SloBurnHigh",
    severity: str = "critical",
    slo: str = "slo-3",
    burn_rate: str = "15.0",
    events: str = "25",
    minutes_ago: int = 90,
    silenced_by: list[str] | None = None,
    extra_labels: dict[str, str] | None = None,
) -> dict[str, Any]:
    starts_at = (_now() - timedelta(minutes=minutes_ago)).isoformat()
    labels: dict[str, str] = {
        "alertname": alertname,
        "severity": severity,
        "slo": slo,
        "burn_rate": burn_rate,
        "events": events,
    }
    if extra_labels:
        labels.update(extra_labels)
    return {
        "fingerprint": f"fp-{alertname}-{slo}",
        "startsAt": starts_at,
        "endsAt": (_now() + timedelta(hours=1)).isoformat(),
        "status": {
            "state": "suppressed" if silenced_by else "active",
            "silencedBy": silenced_by or [],
            "inhibitedBy": [],
        },
        "labels": labels,
        "annotations": {
            "summary": f"{alertname} firing for {slo}",
        },
    }


def _created_issues(web: WebFake) -> list[dict[str, Any]]:
    return [
        req.json
        for req in web.recorded
        if req.method == "POST" and str(req.url).endswith(f"/repos/{_REPO}/issues")
    ]


def _posted_comments(web: WebFake) -> list[dict[str, Any]]:
    return [
        req.json
        for req in web.recorded
        if req.method == "POST"
        and "/comments" in str(req.url)
        and f"/repos/{_REPO}/issues/" in str(req.url)
    ]


def _gh_answer(web: WebFake, method: str, path: str, payload: Any, *, status: int = 200) -> None:
    url = f"{_GH_API}{path}"
    if callable(payload):
        web.serve(
            lambda req: (
                httpx2.Response(status, json=payload(req))
                if req.method == method and str(req.url).split("?", 1)[0] == url.split("?", 1)[0]
                else None
            )
        )
    else:
        web.respond(method, url, status, payload)


def _setup_alertmanager(
    web: WebFake,
    alerts: list[dict[str, Any]],
    silences: list[dict[str, Any]] | None = None,
) -> None:
    web.serve(
        lambda req: (
            httpx2.Response(200, json=alerts)
            if req.method == "GET" and str(req.url).split("?", 1)[0] == f"{_AM_URL}/api/v2/alerts"
            else (
                httpx2.Response(200, json=silences or [])
                if req.method == "GET"
                and str(req.url).split("?", 1)[0] == f"{_AM_URL}/api/v2/silences"
                else None
            )
        )
    )


def _setup_github_repo_base(
    web: WebFake,
    repo: str,
    *,
    required_checks: list[str] | None = None,
    check_runs: list[dict[str, Any]] | None = None,
    commits: list[dict[str, Any]] | None = None,
    releases: list[dict[str, Any]] | None = None,
) -> None:
    _gh_answer(
        web,
        "GET",
        f"/repos/{repo}/branches/main",
        {"name": "main", "commit": {"sha": "abc1234"}},
    )
    _gh_answer(
        web,
        "GET",
        f"/repos/{repo}/rules/branches/main?per_page=100",
        [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [
                        {"context": name} for name in (required_checks or [])
                    ]
                },
            }
        ],
    )
    _gh_answer(
        web,
        "GET",
        f"/repos/{repo}/commits/abc1234/check-runs?per_page=100",
        {"check_runs": check_runs or []},
    )
    _gh_answer(web, "GET", f"/repos/{repo}/commits?sha=main&per_page=20", commits or [])
    _gh_answer(web, "GET", f"/repos/{repo}/releases?per_page=5", releases or [])


def _setup_github_job(
    web: WebFake, job_id: int, *, steps: dict[str, str], status: int = 200
) -> None:
    """Answer the read of the Actions job `job_id` with `steps`: each name and its conclusion."""
    answer = {"steps": [{"name": name, "conclusion": end} for name, end in steps.items()]}
    _gh_answer(web, "GET", f"/repos/{_REPO}/actions/jobs/{job_id}", answer, status=status)


def _setup_github_base(
    web: WebFake,
    *,
    required_checks: list[str] | None = None,
    check_runs: list[dict[str, Any]] | None = None,
    commits: list[dict[str, Any]] | None = None,
    k8s_commits: list[dict[str, Any]] | None = None,
    releases: list[dict[str, Any]] | None = None,
    search_items: Any = None,
) -> None:
    limiter = get_github_rate_limiter()
    reset_epoch = time.time() + 600.0
    for resource in ("core", "search", "graphql"):
        limiter.update_quota(resource, remaining=5000, limit=5000, reset_epoch=reset_epoch)
    _setup_github_repo_base(
        web,
        _REPO,
        required_checks=required_checks,
        check_runs=check_runs,
        commits=commits,
        releases=releases,
    )
    _gh_answer(web, "GET", f"/repos/{_ENV_REPO}/commits?path=k8s&per_page=5", k8s_commits or [])
    web.serve(
        lambda req: (
            httpx2.Response(
                200,
                json={
                    "total_count": len(
                        items := (
                            search_items(req) if callable(search_items) else (search_items or [])
                        )
                    ),
                    "incomplete_results": False,
                    "items": items,
                },
            )
            if req.method == "GET" and str(req.url).startswith(f"{_GH_API}/search/issues")
            else None
        )
    )


def test_configured_trigger_1_uses_sre_guideline_defaults_for_unset_triggers() -> None:
    """Trigger 1 override leaves triggers 2-5 at SRE guideline defaults (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig

    cfg = RoadmapIncidentConfig.model_validate({"triggers": {"burn_rate": 14.4}})
    assert cfg.triggers.burn_rate == 14.4
    assert cfg.triggers.burn_rate_hours == 1.0
    assert cfg.triggers.min_events == 20
    assert cfg.triggers.budget_used_percent == 50.0
    assert cfg.triggers.critical_alert_minutes == 30.0
    assert cfg.triggers.revert_on_main is True
    assert cfg.triggers.red_required_check is True


def test_first_slo_burn_crossing_opens_one_incident_issue(web: WebFake) -> None:
    """Unsilenced SLO burn >= trigger for >= 1 h with >= 20 events opens one incident issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="SloBurnHigh",
        slo="slo-3",
        burn_rate="16.2",
        events="28",
        minutes_ago=75,
    )
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 401}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())
    created = _created_issues(web)
    assert result.opened == [401]
    assert len(created) == 1
    assert "slo-3" in created[0]["title"].lower()
    assert "16.2" in created[0]["body"]


def test_half_budget_spent_opens_one_incident_issue_for_slo(web: WebFake) -> None:
    """Spending >= 50 % of the 28-day budget for an SLO opens one incident issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 402}, status=201)

    result = run_incident_job(
        _REPO,
        config=cfg,
        now=_now(),
        slo_budget_states=[{"slo": "slo-3", "budget_used_percent": 52.5, "events": 40}],
    )
    created = _created_issues(web)
    assert result.opened == [402]
    assert len(created) == 1
    assert "slo-3" in created[0]["title"].lower()
    assert "52.5%" in created[0]["body"]


def test_silenced_slo_burn_alert_opens_no_issue(web: WebFake) -> None:
    """A firing SLO burn alert matched by an active silence opens no incident issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="SloBurnHigh",
        slo="slo-3",
        burn_rate="20.0",
        events="30",
        minutes_ago=90,
    )
    active_silence = {
        "id": "sil-1",
        "status": {"state": "active"},
        "matchers": [{"name": "slo", "value": "slo-3", "isRegex": False, "isEqual": True}],
    }
    _setup_alertmanager(web, [alert], [active_silence])
    _setup_github_base(web)

    result = run_incident_job(_REPO, config=cfg, now=_now())
    assert result.opened == []
    assert _created_issues(web) == []


def test_repeated_trigger_keeps_one_open_issue_and_posts_one_comment(
    web: WebFake,
) -> None:
    """When the same trigger stays active on a second run, it adds one comment and opens no duplicate (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="SloBurnHigh",
        slo="slo-3",
        burn_rate="16.2",
        events="28",
        minutes_ago=75,
    )
    _setup_alertmanager(web, [alert])

    opened_store: list[dict[str, Any]] = []
    _setup_github_base(web, search_items=lambda _req: opened_store)
    _gh_answer(
        web,
        "POST",
        f"/repos/{_REPO}/issues",
        lambda req: (
            opened_store.append(
                {
                    "number": 500,
                    "state": "open",
                    **json.loads(req.content.decode("utf-8") or "{}"),
                }
            ),
            {"number": 500},
        )[1],
        status=201,
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/500/comments", {"id": 99}, status=201)

    first = run_incident_job(_REPO, config=cfg, now=_now())
    second = run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=15))

    assert first.opened == [500]
    assert second.opened == []
    assert second.commented == [500]
    assert len(_created_issues(web)) == 1
    assert len(_posted_comments(web)) == 1


def test_critical_alert_and_node_not_ready_open_one_incident_issue(
    web: WebFake,
) -> None:
    """Unsilenced NodeNotReady active >= 30 min opens one incident issue with rule and labels (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="NodeNotReady",
        severity="critical",
        slo="",
        burn_rate="",
        events="",
        minutes_ago=45,
        extra_labels={"node": "worker-1", "namespace": "kube-system"},
    )
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 501}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())
    created = _created_issues(web)
    assert result.opened == [501]
    assert "NodeNotReady" in created[0]["title"]
    assert "worker-1" in created[0]["body"]


def test_red_required_check_on_main_opens_one_incident_issue(web: WebFake) -> None:
    """A failed required check on main opens one incident issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    _setup_github_base(
        web,
        required_checks=["Tests & Coverage"],
        check_runs=[{"name": "Tests & Coverage", "status": "completed", "conclusion": "failure"}],
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 502}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())
    created = _created_issues(web)
    assert result.opened == [502]
    assert "Tests & Coverage" in created[0]["body"]


def _failed_run(job_id: int, name: str) -> dict[str, Any]:
    """The failed check run of the Actions job `job_id`, as GitHub lists it."""
    return {
        "id": job_id,
        "name": name,
        "status": "completed",
        "conclusion": "failure",
        "html_url": f"https://github.com/{_REPO}/actions/runs/70/job/{job_id}",
    }


_GATE_CHECK_RUNS: list[dict[str, Any]] = [
    _failed_run(9001, "CI gate"),
    _failed_run(9002, "K8s / Validate"),
]
_SCHEMA_ERROR = (
    "ServiceAccount web failed validation: failed downloading schema at "
    "https://raw.githubusercontent.com/example/schema.json - giving up after 3 attempt(s)"
)
# The log of a job as GitHub gives it: the time before each line, the script of a step in its own
# style, and each step of the job.
_GATE_LOG = (
    "2026-11-29T11:39:12.4Z ##[group]Run exit 1\n"
    "2026-11-29T11:39:12.5Z ##[error]A check job failed.\n"
)
_VALIDATE_LOG = (
    "2026-11-29T11:35:30.1Z ##[group]Run make setup\n"
    "2026-11-29T11:35:30.2Z a warning: the last download failed\n"
    "2026-11-29T11:35:32.0Z ##[group]Run kubeconform || echo error\n"
    "2026-11-29T11:35:32.1Z \x1b[36;1mkubeconform || echo error\x1b[0m\n"
    "2026-11-29T11:35:32.2Z   fail-on-cache-miss: false\n"
    f"2026-11-29T11:35:33.9Z \x1b[31m{_SCHEMA_ERROR}\x1b[0m\n"
    "2026-11-29T11:35:33.9Z KubeModelError: the pattern is '^[A-Z][a-z]+$'\n"
    "2026-11-29T11:35:34.0Z 108 resources are valid\n"
    "2026-11-29T11:35:34.0Z ✗ 1 manifest does not resolve\n"
    "2026-11-29T11:35:34.1Z ##[error]Process completed with exit code 1.\n"
    "2026-11-29T11:35:34.2Z ##[group]Run make clean\n"
    "2026-11-29T11:35:34.3Z no error here\n"
)


def _setup_gate_incident(web: WebFake) -> None:
    """The required check `CI gate` and its failed child job `K8s / Validate`; the incident issue
    answer is 601."""
    _setup_github_base(web, required_checks=["CI gate"], check_runs=_GATE_CHECK_RUNS)
    _setup_github_job(web, 9001, steps={"Read the results": "failure"})
    _setup_github_job(web, 9002, steps={"Set up job": "success", "Run kubeconform": "failure"})
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 601}, status=201)


def _answer_log(gh_edge: ProcessFake, job_id: int, answer: ProcessAnswer) -> None:
    """Answer the read of the log of the job `job_id`."""
    gh_edge.answer(mentions("api", f"repos/{_REPO}/actions/jobs/{job_id}/logs"), answer)


def _filed_body(web: WebFake) -> str:
    """The body of the one issue that the incident job files with the trigger of a red check."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    result = run_incident_job(_REPO, config=cfg, now=_now())
    created = _created_issues(web)
    assert result.opened == [601]
    assert len(created) == 1
    return str(created[0]["body"])


def test_gate_required_check_incident_body_names_failed_child_job_and_step(
    web: WebFake, gh_edge: ProcessFake
) -> None:
    """The incident body of a failed gate check names the failed child job, its failed step and
    its error lines, before the gate, whose log names no cause. The last output of the step counts
    as an error line, and a line of the script or of another step does not (#11588)."""
    _setup_gate_incident(web)
    _answer_log(gh_edge, 9001, ProcessAnswer(stdout=_GATE_LOG))
    _answer_log(gh_edge, 9002, ProcessAnswer(stdout=_VALIDATE_LOG))

    body = _filed_body(web)

    evidence = body[body.index("Failed checks of") : body.index("### Timeline")]
    assert evidence == (
        "Failed checks of `abc1234`:\n\n"
        "- `K8s / Validate`: failed step `Run kubeconform`.\n"
        "- `CI gate`: failed step `Read the results`.\n\n"
        "Last error lines of `K8s / Validate`:\n\n"
        f"```\n{_SCHEMA_ERROR}\nKubeModelError: the pattern is '^[A-Z][a-z]+$'\n"
        "✗ 1 manifest does not resolve\n##[error]Process completed with exit code 1.\n```\n\n"
        "Last error lines of `CI gate`:\n\n"
        "```\n##[error]A check job failed.\n```\n\n"
    )


def test_failed_job_log_lines_are_the_last_ones_masked_cut_and_fenced(
    web: WebFake, gh_edge: ProcessFake
) -> None:
    """The body holds the last 10 error lines of a failed job, each masked and at most 500
    characters long, in a fence that a line of the log cannot close (#11588)."""
    _setup_github_base(web, required_checks=["CI gate"], check_runs=[_GATE_CHECK_RUNS[0]])
    _setup_github_job(web, 9001, steps={"Run tests": "failure"})
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 601}, status=201)
    secret = "ghp_" + "A" * 36
    lines = ["##[error]line 0", *(f"error line {number}" for number in range(1, 24))]
    lines += [f"error line 24 token {secret}", "error line 25 ```"]
    lines += ["##[error]error line 26 " + "x" * 600]
    _answer_log(gh_edge, 9001, ProcessAnswer(stdout="\n".join(lines)))

    body = _filed_body(web)

    block = body.split("````\n")[1].splitlines()
    assert [line.split()[2] for line in block] == [str(number) for number in range(17, 27)]
    assert secret not in body
    assert len(block[-1]) == 500


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (ProcessAnswer(returncode=1, stderr="failed to get run log: HTTP 410"), "log is not avail"),
        (ProcessAnswer(stdout="an error that failed no step\n"), "no error line in the log."),
    ],
)
def test_a_job_with_no_error_line_leaves_the_incident_in_place_with_the_reason(
    web: WebFake, gh_edge: ProcessFake, answer: ProcessAnswer, reason: str
) -> None:
    """A log that GitHub does not give, or that names no error, keeps the incident and gives the
    reason in the entry of the job (#11588)."""
    _setup_gate_incident(web)
    _answer_log(gh_edge, 9001, ProcessAnswer(stdout=_GATE_LOG))
    _answer_log(gh_edge, 9002, answer)

    body = _filed_body(web)

    assert f"- `K8s / Validate`: failed step `Run kubeconform`; {reason}" in body
    assert "HTTP 410" not in body


def test_a_failed_check_with_no_readable_job_keeps_the_incident(
    web: WebFake, gh_edge: ProcessFake
) -> None:
    """A check of another app, a job that GitHub does not give and a log that `gh` refuses with an
    error each keep an entry in the body (#11588)."""
    other = {**_failed_run(1, "CodeQL"), "html_url": f"https://github.com/{_REPO}/runs/1"}
    _setup_github_base(web, required_checks=["CI gate"], check_runs=[other, _GATE_CHECK_RUNS[0]])
    _setup_github_job(web, 9001, steps={}, status=404)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 601}, status=201)
    refused = ProcessAnswer(returncode=1, stderr="gh: Bad credentials (HTTP 401)")
    _answer_log(gh_edge, 9001, refused)

    body = _filed_body(web)

    assert "- `CodeQL`: no GitHub Actions job.\n" in body
    assert "- `CI gate`: failed step not available; log is not available.\n" in body


def test_the_incident_reads_the_log_of_five_failed_jobs(web: WebFake, gh_edge: ProcessFake) -> None:
    """The body names each failed job, and the job reads the log of the first five (#11588)."""
    jobs = [_failed_run(9000 + number, f"Shard {number}") for number in range(1, 8)]
    _setup_github_base(web, required_checks=["Shard 7"], check_runs=jobs)
    for number in range(1, 8):
        _setup_github_job(web, 9000 + number, steps={"Run tests": "failure"})
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 601}, status=201)
    gh_edge.answer(mentions("api", "/actions/jobs/"), ProcessAnswer(stdout=_GATE_LOG))

    body = _filed_body(web)

    assert body.count("failed step `Run tests`") == 7
    assert body.count("log not read.") == 2
    assert len(gh_argv(gh_edge)) == 5


def test_two_red_required_checks_of_one_commit_share_one_read_of_the_logs(
    web: WebFake, gh_edge: ProcessFake
) -> None:
    """Each required check that failed on the commit gets its incident with the same evidence, and
    the run reads each log one time (#11588)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    _setup_github_base(
        web, required_checks=["CI gate", "K8s / Validate"], check_runs=_GATE_CHECK_RUNS
    )
    for job_id in (9001, 9002):
        _setup_github_job(web, job_id, steps={"Run tests": "failure"})
        _answer_log(gh_edge, job_id, ProcessAnswer(stdout=_GATE_LOG))
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 601}, status=201)
    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})

    run_incident_job(_REPO, config=cfg, now=_now())

    bodies = [str(issue["body"]) for issue in _created_issues(web)]
    assert [body.count("##[error]A check job failed.") for body in bodies] == [2, 2]
    assert len(gh_argv(gh_edge)) == 2


def test_an_open_incident_of_a_red_check_reads_no_job(web: WebFake, gh_edge: ProcessFake) -> None:
    """A round that finds the incident open reads no job and no log: only a new body holds them
    (#11588)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.incident import evaluate_required_check_triggers

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    _setup_gate_incident(web)

    signals = evaluate_required_check_triggers(
        get_github_session(), _REPO, cfg.triggers, now=_now()
    )

    assert [signal.class_key for signal in signals] == ["red-check:CI gate"]
    assert not [req for req in web.recorded if "/actions/jobs/" in str(req.url)]
    assert gh_argv(gh_edge) == []


_WORKFLOW_RUNS_PATH = f"/repos/{_REPO}/actions/runs?head_sha=abc1234&per_page=100"


def _failed_check_with_suite(suite_id: int | None = 455) -> dict[str, Any]:
    """The failed check run `CI gate`, with the check suite `suite_id`, or none."""
    run: dict[str, Any] = {
        "id": 9001,
        "name": "CI gate",
        "status": "completed",
        "conclusion": "failure",
        "html_url": f"https://github.com/{_REPO}/actions/runs/70/job/9001",
    }
    if suite_id is not None:
        run["check_suite"] = {"id": suite_id}
    return run


def _workflow_run(
    *, run_attempt: int, status: str, minutes_ago: int, suite_id: int = 455
) -> dict[str, Any]:
    return {
        "check_suite_id": suite_id,
        "run_attempt": run_attempt,
        "status": status,
        "updated_at": (_now() - timedelta(minutes=minutes_ago)).isoformat(),
    }


def _setup_check_and_runs(
    web: WebFake,
    *,
    check: dict[str, Any] | None = None,
    runs: list[dict[str, Any]] | None = None,
    runs_status: int = 200,
) -> None:
    _setup_github_base(
        web, required_checks=["CI gate"], check_runs=[check or _failed_check_with_suite()]
    )
    _gh_answer(web, "GET", _WORKFLOW_RUNS_PATH, {"workflow_runs": runs or []}, status=runs_status)


def _required_check_signals(web: WebFake) -> list[str]:
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.incident import evaluate_required_check_triggers

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    signals = evaluate_required_check_triggers(
        get_github_session(), _REPO, cfg.triggers, now=_now()
    )
    return [signal.class_key for signal in signals]


@pytest.mark.parametrize(
    "run",
    [
        _workflow_run(run_attempt=1, status="completed", minutes_ago=5),
        _workflow_run(run_attempt=1, status="in_progress", minutes_ago=1),
        _workflow_run(run_attempt=2, status="in_progress", minutes_ago=1),
    ],
)
def test_a_red_check_of_a_first_attempt_or_an_unfinished_run_files_no_incident(
    web: WebFake, run: dict[str, Any]
) -> None:
    """A red required check of `main` files no incident while its workflow run is not completed,
    and not when its first attempt completed less than 15 minutes ago (#12317)."""
    _setup_check_and_runs(web, runs=[run])

    assert _required_check_signals(web) == []


@pytest.mark.parametrize(
    "run",
    [
        _workflow_run(run_attempt=2, status="completed", minutes_ago=5),
        _workflow_run(run_attempt=1, status="completed", minutes_ago=15),
    ],
)
def test_a_red_check_of_a_second_attempt_or_an_old_first_attempt_files_the_incident(
    web: WebFake, run: dict[str, Any]
) -> None:
    """A red required check of `main` files the incident when its workflow run completed in its
    second attempt, or when its first attempt ended 15 minutes ago or more (#12317)."""
    _setup_check_and_runs(web, runs=[run])

    assert _required_check_signals(web) == ["red-check:CI gate"]


def test_a_red_check_with_no_check_suite_files_the_incident(web: WebFake) -> None:
    """A red required check whose check run names no check suite files the incident (#12317)."""
    _setup_check_and_runs(
        web,
        check=_failed_check_with_suite(None),
        runs=[_workflow_run(run_attempt=1, status="completed", minutes_ago=5)],
    )

    assert _required_check_signals(web) == ["red-check:CI gate"]


def test_a_refused_read_of_the_workflow_runs_files_the_incident(web: WebFake) -> None:
    """A failed read of the workflow runs of the head commit files the incident with no error
    (#12317)."""
    _setup_check_and_runs(web, runs_status=403)

    assert _required_check_signals(web) == ["red-check:CI gate"]


def test_a_workflow_run_reply_with_no_list_files_the_incident(web: WebFake) -> None:
    """A reply of the workflow-run read with no list of runs files the incident (#12317)."""
    _setup_github_base(web, required_checks=["CI gate"], check_runs=[_failed_check_with_suite()])
    _gh_answer(web, "GET", _WORKFLOW_RUNS_PATH, {"workflow_runs": "not-a-list"})

    assert _required_check_signals(web) == ["red-check:CI gate"]


@pytest.mark.parametrize(
    "updated_at",
    [None, 123, "not-a-date", _now().replace(tzinfo=None).isoformat()],
)
def test_a_workflow_run_with_no_usable_end_time_files_the_incident(
    web: WebFake, updated_at: Any
) -> None:
    """A workflow run whose end time is absent, not text, not ISO 8601 or has no time zone
    gives no grace window, so the incident is filed (#12317)."""
    run = _workflow_run(run_attempt=1, status="completed", minutes_ago=5)
    run["updated_at"] = updated_at
    _setup_check_and_runs(web, runs=[run])

    assert _required_check_signals(web) == ["red-check:CI gate"]


def test_refine_input_of_an_incident_holds_failed_child_job_lines(
    web: WebFake, gh_edge: ProcessFake
) -> None:
    """The refine proposal request of a filed incident holds the failed job, step and error lines
    of its body (#11588)."""
    from devops_cli.roadmap.refine.refine import _proposal_request
    from devops_cli.roadmap.stores.store import Item
    from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

    _setup_gate_incident(web)
    _answer_log(gh_edge, 9001, ProcessAnswer(stdout=_GATE_LOG))
    _answer_log(gh_edge, 9002, ProcessAnswer(stdout=_VALIDATE_LOG))
    body = _filed_body(web)
    store = InMemoryRoadmapStore(repo=_REPO)
    item = Item(
        number=601,
        title="fix(ci): incident on required check CI gate",
        url=f"https://github.com/{_REPO}/issues/601",
        body=body,
    )

    request = _proposal_request(item, body, (), None, None, None, None, store, "", None, _REPO)

    assert "`K8s / Validate`: failed step `Run kubeconform`" in request["body"]
    assert _SCHEMA_ERROR in request["body"]


def test_red_non_required_check_on_main_opens_no_issue(web: WebFake) -> None:
    """A failed check not required by main's ruleset opens no incident issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    _setup_github_base(
        web,
        required_checks=["Tests & Coverage"],
        check_runs=[
            {
                "name": "Tests & Coverage",
                "status": "completed",
                "conclusion": "success",
            },
            {"name": "Optional Lint", "status": "completed", "conclusion": "failure"},
        ],
    )

    result = run_incident_job(_REPO, config=cfg, now=_now())
    assert result.opened == []
    assert _created_issues(web) == []


def test_revert_commit_on_main_opens_one_incident_issue(web: WebFake) -> None:
    """A revert commit on main opens one incident issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    _setup_github_base(
        web,
        commits=[
            {
                "sha": "deadbeef1234",
                "commit": {
                    "message": 'Revert "feat: break proxy"',
                    "committer": {"date": "2026-11-29T11:30:00Z"},
                },
            }
        ],
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 503}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())
    created = _created_issues(web)
    assert result.opened == [503]
    assert "deadbee" in created[0]["body"]


def test_closed_revert_issue_files_no_new_incident_issue(web: WebFake) -> None:
    """A revert class that already has a closed issue files no new issue (#11765)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    _setup_github_base(
        web,
        commits=[
            {
                "sha": "deadbeef1234",
                "commit": {
                    "message": 'Revert "feat: break proxy"',
                    "committer": {"date": "2026-11-29T11:30:00Z"},
                },
            }
        ],
        search_items=[
            {
                "number": 480,
                "state": "closed",
                "body": "<!-- devops-incident-class: revert:deadbee -->\nIncident body",
                "assignees": [],
            }
        ],
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 511}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())

    assert _created_issues(web) == []
    assert result.opened == []


def test_open_revert_issue_gets_no_repeat_comment(web: WebFake) -> None:
    """A revert class writes no repeat comment on its open issue (#11765)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate({"mode": "on", "env_tree_repo": _ENV_REPO})
    opened_store: list[dict[str, Any]] = []
    _setup_github_base(
        web,
        commits=[
            {
                "sha": "deadbeef1234",
                "commit": {
                    "message": 'Revert "feat: break proxy"',
                    "committer": {"date": "2026-11-29T11:30:00Z"},
                },
            }
        ],
        search_items=lambda _req: opened_store,
    )
    _gh_answer(
        web,
        "POST",
        f"/repos/{_REPO}/issues",
        lambda req: (
            opened_store.append(
                {
                    "number": 505,
                    "state": "open",
                    **json.loads(req.content.decode("utf-8") or "{}"),
                }
            ),
            {"number": 505},
        )[1],
        status=201,
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/505/comments", {"id": 98}, status=201)

    first = run_incident_job(_REPO, config=cfg, now=_now())
    second = run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=15))

    assert first.opened == [505]
    assert second.opened == []
    assert second.commented == []
    assert _posted_comments(web) == []
    assert len(_created_issues(web)) == 1


def test_closed_slo_burn_issue_still_files_a_new_incident_issue(web: WebFake) -> None:
    """A closed issue of a non-revert class does not stop a new issue (#11765)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="SloBurnHigh",
        slo="slo-3",
        burn_rate="16.2",
        events="28",
        minutes_ago=75,
    )
    _setup_alertmanager(web, [alert])
    _setup_github_base(
        web,
        search_items=[
            {
                "number": 481,
                "state": "closed",
                "body": "<!-- devops-incident-class: slo-burn:slo-3 -->\nIncident body",
                "assignees": [],
            }
        ],
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 512}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())

    assert result.opened == [512]
    assert len(_created_issues(web)) == 1


def test_public_text_masking_omits_non_allowlisted_rfc1918_and_security_values(
    web: WebFake,
) -> None:
    """Non-allowlisted keys, RFC 1918 addresses, and security-class values never reach the issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="NodeNotReady",
        severity="critical",
        slo="",
        minutes_ago=45,
        extra_labels={
            "node": "192.168.10.42",
            "namespace": "CVE-2026-9999 vulnerability exploit",
            "secret_debug_key": "do-not-publish-value",
            "internal_ip": "10.24.0.5",
        },
    )
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 504}, status=201)

    run_incident_job(_REPO, config=cfg, now=_now())
    body = _created_issues(web)[0]["body"]
    assert "secret_debug_key" not in body
    assert "do-not-publish-value" not in body
    assert "192.168.10.42" not in body
    assert "10.24.0.5" not in body
    assert "CVE-2026-9999" not in body


def test_incident_issue_holds_timeline_rows_for_alerts_releases_and_k8s_commits(
    web: WebFake,
) -> None:
    """First incident issue body holds alert, release, and env-tree k8s/ commit timeline rows (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(alertname="NodeNotReady", severity="critical", slo="", minutes_ago=45)
    _setup_alertmanager(web, [alert])
    _setup_github_base(
        web,
        releases=[{"tag_name": "v1.42.0", "published_at": "2026-11-29T10:15:00Z"}],
        k8s_commits=[
            {
                "sha": "cafe12345678",
                "commit": {
                    "message": "chore(k8s): bump gateway limit",
                    "committer": {"date": "2026-11-29T11:00:00Z"},
                },
            }
        ],
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 505}, status=201)

    run_incident_job(_REPO, config=cfg, now=_now())
    body = _created_issues(web)[0]["body"]
    assert "NodeNotReady" in body
    assert "v1.42.0" in body
    assert "cafe123" in body


def test_incident_job_makes_no_mitigation_calls(web: WebFake) -> None:
    """The incident job only opens/comments on incident issues and makes zero revert/pause/GitOps calls (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _alert(
        alertname="SloBurnHigh",
        slo="slo-3",
        burn_rate="16.2",
        events="28",
        minutes_ago=75,
    )
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 506}, status=201)

    run_incident_job(_REPO, config=cfg, now=_now())
    mutations = [(req.method, str(req.url)) for req in web.recorded if req.method != "GET"]
    assert len(mutations) == 1
    assert mutations[0][0] == "POST"
    assert mutations[0][1].endswith(f"/repos/{_REPO}/issues")


def test_incident_row_defaults_to_mode_plan_and_writes_no_issue(web: WebFake) -> None:
    """Incident row settings default to mode='plan', which evaluates triggers without opening an issue (#5477)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    assert cfg.mode == "plan"

    alert = _alert(
        alertname="SloBurnHigh",
        slo="slo-3",
        burn_rate="16.2",
        events="28",
        minutes_ago=75,
    )
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)

    result = run_incident_job(_REPO, config=cfg, now=_now())
    assert len(result.planned_signals) == 1
    assert result.opened == []
    assert _created_issues(web) == []


def test_incident_edge_branches_and_github_error_fallbacks() -> None:
    """Cover sanitization, silence/duration/SLO edge branches, mode='off', and GitHub error fallbacks (#5477)."""
    from devops_cli.config.settings import (
        RoadmapIncidentConfig,
        RoadmapIncidentJobTriggersConfig,
    )
    from devops_cli.exceptions import GitHubOperationError
    from devops_cli.roadmap.incident import (
        build_incident_timeline,
        evaluate_alertmanager_triggers,
        evaluate_required_check_triggers,
        evaluate_revert_commit_triggers,
        evaluate_slo_budget_triggers,
        is_alert_silenced,
        run_incident_job,
        sanitize_public_text,
    )

    assert sanitize_public_text("") == ""

    # Mode 'off' exits early without querying Alertmanager or GitHub.
    off_cfg = RoadmapIncidentConfig.model_validate({"mode": "off"})
    assert run_incident_job(_REPO, config=off_cfg, now=_now()).mode == "off"

    # Silence/alert edge cases: inactive silence, empty matchers, regex matcher, silenced status, non-mapping labels.
    assert is_alert_silenced({"status": {"silencedBy": ["s1"]}, "labels": {"a": "1"}}, [])
    assert not is_alert_silenced({"labels": "bad"}, [])
    silences = [
        {"status": {"state": "expired"}, "matchers": [{"name": "a", "value": "1"}]},
        {"status": {"state": "active"}, "matchers": []},
        {
            "status": {"state": "active"},
            "matchers": [{"name": "slo", "value": "slo-.*", "isRegex": True}],
        },
    ]
    assert is_alert_silenced({"labels": {"slo": "slo-9"}}, silences)

    triggers = RoadmapIncidentJobTriggersConfig.model_validate({})
    alerts = [
        {"labels": "not-a-mapping", "startsAt": "bad-ts"},
        {"labels": {"alertname": "Minor", "severity": "warning"}, "startsAt": None},
    ]
    assert evaluate_alertmanager_triggers(alerts, [], triggers, now=_now()) == []

    # SLO budget skips missing slo/percent and sub-threshold event counts.
    budgets = [
        {"slo": "", "budget_used_percent": 90},
        {"slo": "slo-low", "budget_used_percent": 90, "events": 5},
        {"slo": "slo-ok", "budget_used_percent": 10, "events": 100},
    ]
    assert evaluate_slo_budget_triggers(budgets, triggers, now=_now()) == []

    class _ErrorSession:
        def __init__(self, response: Any = None, *, fail: bool = False) -> None:
            self._response = response
            self._fail = fail

        def rest(self, _method: str, _path: str) -> Any:
            if self._fail:
                raise GitHubOperationError("boom")
            return self._response

    failing: Any = _ErrorSession(fail=True)
    assert evaluate_required_check_triggers(failing, "no-slash", triggers, now=_now()) == []
    assert evaluate_revert_commit_triggers(failing, "no-slash", triggers, now=_now()) == []
    assert evaluate_required_check_triggers(failing, _REPO, triggers, now=_now()) == []
    assert evaluate_revert_commit_triggers(failing, _REPO, triggers, now=_now()) == []
    assert build_incident_timeline(failing, _REPO, _ENV_REPO, []) == []

    # Non-list / non-dict / non-revert payloads are handled cleanly without crashing.
    not_a_list: Any = _ErrorSession({"not": "list"})
    assert evaluate_revert_commit_triggers(not_a_list, _REPO, triggers, now=_now()) == []
    assert build_incident_timeline(not_a_list, _REPO, _ENV_REPO, []) == []
    non_dict_entries: Any = _ErrorSession(
        ["not-a-dict", {"sha": "123", "commit": {"message": "feat: ok"}}]
    )
    assert evaluate_revert_commit_triggers(non_dict_entries, _REPO, triggers, now=_now()) == []


def test_run_incident_adapter_skips_empty_repo_and_delegates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The registered `incident` row skips empty repos and delegates to `run_incident_job` (#5477)."""
    from devops_cli.roadmap import incident as incident_mod
    from devops_cli.roadmap.run import NO_MODEL_ROWS, JobOutcome

    incident_row = next(row for row in NO_MODEL_ROWS if row.name == "incident")
    assert incident_row.runner(repo="") == JobOutcome()

    called: list[tuple[str, str, datetime | None]] = []

    def _fake_run_incident_job(
        repo: str, *, config: Any, now: datetime | None = None, **_: Any
    ) -> Any:
        called.append((repo, config.mode, now))
        return incident_mod.IncidentRunResult(mode=config.mode)

    monkeypatch.setattr(incident_mod, "run_incident_job", _fake_run_incident_job)
    stamp = _now()
    outcome = incident_row.runner(repo=_REPO, now=stamp)
    assert outcome == JobOutcome()
    assert len(called) == 1
    assert called[0][0] == _REPO
    assert called[0][2] == stamp


def test_raise_incident_alarm_files_one_issue_and_comments_on_a_repeat(
    github_api: GitHubApiFake,
) -> None:
    """The second alarm of one class makes no second issue: it comments on the open one (#5477)."""
    from devops_cli.github.client import GitHubClient
    from devops_cli.github.session import get_github_session
    from devops_cli.roadmap.incident import raise_incident_alarm

    get_github_rate_limiter().update_quota(
        "search", remaining=5000, limit=5000, reset_epoch=time.time() + 600.0
    )
    client = GitHubClient(get_github_session())
    stored: dict[int, dict[str, Any]] = {}
    comments: list[str] = []

    def _serve(req: httpx2.Request) -> httpx2.Response | None:
        path = req.url.path
        if req.method == "POST" and path == f"/repos/{_REPO}/issues":
            payload = json.loads(req.content.decode("utf-8") or "{}")
            num = len(stored) + 10
            labels = [{"name": item} for item in payload.pop("labels", [])]
            stored[num] = {"number": num, "state": "open", "labels": labels, **payload}
            return github_json({"number": num}, status=201)
        if req.method == "GET" and path == "/search/issues":
            query = str(req.url.params.get("q") or "")
            phrase = query.split('"', 2)[1] if '"' in query else ""
            matched = [item for item in stored.values() if not phrase or phrase in item["body"]]
            return github_json(
                {
                    "total_count": len(matched),
                    "incomplete_results": False,
                    "items": matched,
                }
            )
        if req.method == "POST" and path.endswith("/comments"):
            comments.append(json.loads(req.content.decode("utf-8") or "{}")["body"])
            return github_json({"id": len(comments)}, status=201)
        return None

    github_api.serve(_serve)
    alarm = {
        "search_marker": "devops-incident-class",
        "marker": "<!-- devops-incident-class: slo-3 -->",
        "title": "fix(monitoring): incident on SLO slo-3",
        "repeat_comment": "Repeated breach at T+15m",
        "labels": ("type/bug", "scope/monitoring"),
    }

    def unread_body() -> str:
        raise AssertionError("the alarm reads the body of an open issue")

    first = raise_incident_alarm(
        client,
        _REPO,
        body=lambda: (
            "First breach\n<!-- devops-incident-class -->\n<!-- devops-incident-class: slo-3 -->\n"
        ),
        **alarm,
    )
    second = raise_incident_alarm(client, _REPO, body=unread_body, **alarm)

    from devops_cli.roadmap.stores.comment_registry import parse_key_line

    assert (first.filed, first.number, second.filed, second.number) == (
        True,
        10,
        False,
        10,
    )
    assert len(comments) == 1
    assert parse_key_line(comments[0]) is not None
    assert (
        comments[0].rsplit("\n", 1)[0]
        == "<!-- devops roadmap incident -->\nRepeated breach at T+15m"
    )


def _ci_job_time_alert(
    *,
    ci_workflow: str = "CI Quality Gate",
    ci_job: str = "test-shard-1",
    ci_branch: str = "main",
    severity: str = "warning",
    minutes_ago: int = 15,
    extra_labels: dict[str, str] | None = None,
) -> dict[str, Any]:
    starts_at = (_now() - timedelta(minutes=minutes_ago)).isoformat()
    labels: dict[str, str] = {
        "alertname": "CIJobTimeOverBudget",
        "severity": severity,
        "ci_workflow": ci_workflow,
        "ci_job": ci_job,
        "ci_branch": ci_branch,
    }
    if extra_labels:
        labels.update(extra_labels)
    return {
        "fingerprint": f"fp-ci-{ci_workflow}-{ci_job}-{ci_branch}",
        "startsAt": starts_at,
        "endsAt": (_now() + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": labels,
        "annotations": {"mean_seconds": "410", "limit_seconds": "360"},
    }


def test_ci_job_time_alert_opens_one_p0_ci_issue_with_allowlisted_labels(
    web: WebFake,
) -> None:
    """Firing CIJobTimeOverBudget alert opens one P0 scope/ci issue filtering labels via
    ALLOWED_ALERT_LABELS (#7513)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import ALLOWED_ALERT_LABELS, run_incident_job

    assert {"ci_workflow", "ci_job", "ci_branch"} <= ALLOWED_ALERT_LABELS
    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _ci_job_time_alert(extra_labels={"unlisted_tag": "drop-me-value"})
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 701}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())

    created = _created_issues(web)
    assert result.opened == [701]
    assert len(created) == 1
    assert created[0]["title"].startswith("fix(ci):")
    assert "test-shard-1" in created[0]["title"]
    assert created[0]["labels"] == [
        "type/bug",
        "scope/ci",
        "status/new",
        "priority/p0-critical",
    ]
    body = created[0]["body"]
    assert ("ci_workflow" in body, "ci_job" in body, "ci_branch" in body) == (
        True,
        True,
        True,
    )
    assert ("CI Quality Gate" in body, "410" in body, "360" in body) == (
        True,
        True,
        True,
    )
    assert ("unlisted_tag" in body, "drop-me-value" in body) == (False, False)


def test_ci_job_time_alert_repeat_comments_without_opening_second_issue(
    web: WebFake,
) -> None:
    """Repeated CIJobTimeOverBudget alerts comment once on the open issue and open no second
    issue (#7513)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _ci_job_time_alert()
    _setup_alertmanager(web, [alert])
    opened_store: list[dict[str, Any]] = []
    _setup_github_base(web, search_items=lambda _req: opened_store)
    _gh_answer(
        web,
        "POST",
        f"/repos/{_REPO}/issues",
        lambda req: (
            opened_store.append(
                {
                    "number": 702,
                    "state": "open",
                    **json.loads(req.content.decode("utf-8") or "{}"),
                }
            ),
            {"number": 702},
        )[1],
        status=201,
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/702/comments", {"id": 88}, status=201)

    first = run_incident_job(_REPO, config=cfg, now=_now())
    second = run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=15))

    assert (first.opened, second.opened, second.commented) == ([702], [], [702])
    assert len(_created_issues(web)) == 1
    assert len(_posted_comments(web)) == 1


def test_an_alarm_that_stays_active_for_three_runs_posts_one_comment_without_the_summary(
    web: WebFake,
) -> None:
    """The repeat comment holds the class key and the start of the alert, no summary and no run
    time: the body of the issue holds the summary, and a text that changes on each run would post
    a new comment every 11 minutes while the alarm stays active (#6193, #9613)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _ci_job_time_alert()
    _setup_alertmanager(web, [alert])
    held: list[dict[str, Any]] = []
    _setup_github_base(web, search_items=lambda _req: held)
    _gh_answer(
        web,
        "POST",
        f"/repos/{_REPO}/issues",
        lambda req: (
            held.append(
                {"number": 702, "state": "open", **json.loads(req.content.decode("utf-8") or "{}")}
            ),
            {"number": 702},
        )[1],
        status=201,
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/702/comments", {"id": 88}, status=201)
    _gh_answer(
        web,
        "GET",
        f"/repos/{_REPO}/issues/702/comments?per_page=100",
        lambda _req: [
            {"id": 88 + n, "body": posted["body"], "user": {"login": "bot"}}
            for n, posted in enumerate(_posted_comments(web))
        ],
    )

    run_times = [_now() + timedelta(minutes=11 * n) for n in range(3)]
    runs = [run_incident_job(_REPO, config=cfg, now=run_time) for run_time in run_times]

    (comment,) = _posted_comments(web)
    text = comment["body"]
    summary = held[0]["body"].split("\n\n")[1]
    assert (
        [run.opened for run in runs],
        summary in text,
        [run_time.isoformat() in text for run_time in run_times],
        alert["startsAt"] in text,
        "remains active." in text,
    ) == ([[702], [], []], False, [False, False, False], True, True)


def test_ci_job_time_alert_with_critical_severity_opens_only_one_issue(web: WebFake) -> None:
    """CIJobTimeOverBudget with severity=critical past critical_alert_minutes files one issue,
    not a duplicate critical alert (#7513)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _ci_job_time_alert(severity="critical", minutes_ago=60)
    _setup_alertmanager(web, [alert])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 703}, status=201)

    result = run_incident_job(_REPO, config=cfg, now=_now())

    created = _created_issues(web)
    assert result.opened == [703]
    assert len(created) == 1
    assert created[0]["title"].startswith("fix(ci):")
    assert "scope/ci" in created[0]["labels"]
    assert "scope/monitoring" not in created[0]["labels"]


def test_silenced_ci_job_time_alert_opens_no_issue_and_posts_no_comment(
    web: WebFake,
) -> None:
    """A silenced CIJobTimeOverBudget alert files no issue and posts no comment (#7513)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    alert = _ci_job_time_alert()
    silence = {
        "id": "sil-ci-1",
        "status": {"state": "active"},
        "matchers": [
            {
                "name": "alertname",
                "value": "CIJobTimeOverBudget",
                "isRegex": False,
                "isEqual": True,
            }
        ],
    }
    _setup_alertmanager(web, [alert], [silence])
    _setup_github_base(web)

    result = run_incident_job(_REPO, config=cfg, now=_now())

    assert result.opened == []
    assert result.commented == []
    assert _created_issues(web) == []
    assert _posted_comments(web) == []


def _two_repo_settings() -> Any:
    """The settings of a Service that runs two repositories with the incident row in mode `on`."""
    from devops_cli.config.settings import Settings

    return Settings.model_validate(
        {
            "service": {"repos": [_REPO, _SECOND_REPO]},
            "roadmap": {
                "incident": {
                    "mode": "on",
                    "alertmanager_url": _AM_URL,
                    "env_tree_repo": _ENV_REPO,
                }
            },
        }
    )


def _incident_row(name: str) -> Any:
    """The row of `NO_MODEL_ROWS` that is named `name`."""
    from devops_cli.roadmap.run import NO_MODEL_ROWS

    return next(row for row in NO_MODEL_ROWS if row.name == name)


def test_incident_repo_triggers_survive_alertmanager_connect_error(
    web: WebFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A refused Alertmanager read stops no repository trigger: the `incident` row still evaluates
    the required-check and revert triggers of its repository, and reads no Alertmanager state
    (#9192). The step of CronJob `roadmap-incident` reads Alertmanager (#9469)."""
    from devops_cli.roadmap import incident as incident_mod
    from devops_cli.roadmap import run as run_mod
    from devops_cli.roadmap.run import JobOutcome

    monkeypatch.setattr(run_mod, "load_settings", _two_repo_settings)
    _setup_github_base(web)
    _setup_github_repo_base(web, _SECOND_REPO)

    def _refuse(_url: str) -> Any:
        raise httpx2.ConnectError("Connection refused")

    called: list[str] = []
    required = incident_mod.evaluate_required_check_triggers
    revert = incident_mod.evaluate_revert_commit_triggers

    def _required(*args: Any, **kwargs: Any) -> Any:
        called.append("required")
        return required(*args, **kwargs)

    def _revert(*args: Any, **kwargs: Any) -> Any:
        called.append("revert")
        return revert(*args, **kwargs)

    monkeypatch.setattr(incident_mod, "fetch_alertmanager_state", _refuse)
    monkeypatch.setattr(incident_mod, "evaluate_required_check_triggers", _required)
    monkeypatch.setattr(incident_mod, "evaluate_revert_commit_triggers", _revert)

    assert _incident_row("incident").runner(repo=_REPO, now=_now()) == JobOutcome()
    assert called == ["required", "revert"]


def test_incident_row_sends_no_alertmanager_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """The `incident` row of each repository calls `run_incident_job` with
    `include_global_triggers=False`, so a failed Alertmanager read stops no repository trigger
    (#9192)."""
    from devops_cli.roadmap import incident as incident_mod
    from devops_cli.roadmap import run as run_mod
    from devops_cli.roadmap.run import JobOutcome

    monkeypatch.setattr(run_mod, "load_settings", _two_repo_settings)
    calls: list[dict[str, Any]] = []

    def _fake_run_incident_job(repo: str, *, config: Any, **kwargs: Any) -> Any:
        calls.append({"repo": repo, **kwargs})
        return incident_mod.IncidentRunResult(mode=config.mode)

    monkeypatch.setattr(incident_mod, "run_incident_job", _fake_run_incident_job)

    incident_row = _incident_row("incident")
    for repo in (_REPO, _SECOND_REPO):
        assert incident_row.runner(repo=repo, now=_now()) == JobOutcome()

    assert [call["repo"] for call in calls] == [_REPO, _SECOND_REPO]
    assert [call["include_global_triggers"] for call in calls] == [False, False]


def test_incident_row_keeps_per_repo_triggers_for_second_repo(
    web: WebFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The `incident` row of each repository evaluates its per-repo triggers (`revert_on_main`) and
    reads no Alertmanager state, so the first repository files no alert issue (#8897, #9192)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap import run as run_mod
    from devops_cli.roadmap.incident import run_incident_job

    monkeypatch.setattr(run_mod, "load_settings", _two_repo_settings)

    _setup_alertmanager(web, [_ci_job_time_alert()])
    _setup_github_base(web)
    _setup_github_repo_base(
        web,
        _SECOND_REPO,
        commits=[
            {
                "sha": "deadbeef1234",
                "commit": {
                    "message": 'Revert "feat: break build"',
                    "committer": {"date": _now().isoformat()},
                },
            }
        ],
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 706}, status=201)
    _gh_answer(web, "POST", f"/repos/{_SECOND_REPO}/issues", {"number": 707}, status=201)

    incident_row = _incident_row("incident")
    incident_row.runner(repo=_REPO, now=_now())
    incident_row.runner(repo=_SECOND_REPO, now=_now())

    issue_posts = [
        req for req in web.recorded if req.method == "POST" and req.url.endswith("/issues")
    ]
    assert [req.url for req in issue_posts] == [f"{_GH_API}/repos/{_SECOND_REPO}/issues"]
    assert issue_posts[0].json["title"].startswith("fix(ci): incident on revert commit")

    # SLO-budget triggers are also suppressed when include_global_triggers=False.
    cfg = RoadmapIncidentConfig.model_validate({"mode": "on"})
    slo_only = run_incident_job(
        _REPO,
        config=cfg,
        now=_now(),
        slo_budget_states=[{"slo": "slo-1", "budget_used_percent": 75.0, "events": 25}],
        include_global_triggers=False,
    )
    assert slo_only.opened == []


def _commander_run(
    web: WebFake, commander: str | None, *, assignable: bool = True
) -> tuple[Any, Any]:
    """Run the incident job two times, 15 minutes apart, while one SLO burn alert fires: the first
    run opens the issue, and the second comments on it. `GET /repos/<repo>/assignees/<login>`
    answers 204 for an `assignable` commander, else 404, as GitHub does ("Check if a user can be
    assigned")."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    settings: dict[str, Any] = {"mode": "on", "alertmanager_url": _AM_URL}
    if commander is not None:
        settings["commander"] = commander
        _gh_answer(
            web,
            "GET",
            f"/repos/{_REPO}/assignees/{commander}",
            None,
            status=204 if assignable else 404,
        )
    cfg = RoadmapIncidentConfig.model_validate(settings)
    _setup_alertmanager(web, [_alert(burn_rate="16.2", events="28", minutes_ago=75)])
    opened_store: list[dict[str, Any]] = []
    _setup_github_base(web, search_items=lambda _req: opened_store)
    _gh_answer(
        web,
        "POST",
        f"/repos/{_REPO}/issues",
        lambda req: (
            opened_store.append(
                {"number": 510, "state": "open", **json.loads(req.content.decode("utf-8") or "{}")}
            ),
            {"number": 510},
        )[1],
        status=201,
    )
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/510/comments", {"id": 98}, status=201)
    first = run_incident_job(_REPO, config=cfg, now=_now())
    second = run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=15))
    return first, second


def test_new_incident_issue_assigns_the_commander(web: WebFake) -> None:
    """A new incident issue holds the login of `roadmap.incident.commander` as its one assignee,
    so GitHub notifies the commander on a path that is not the chat channel (#9469). The second
    run finds the commander on the open issue, so it sends no second assignee check (#9613)."""
    first, second = _commander_run(web, "octocat")

    assert (first.opened, second.commented) == ([510], [510])
    assert [issue["assignees"] for issue in _created_issues(web)] == [["octocat"]]
    assert [sorted(comment) for comment in _posted_comments(web)] == [["body"]]
    assert [(req.method, req.url) for req in web.recorded if "/assignees" in req.url] == [
        ("GET", f"{_GH_API}/repos/{_REPO}/assignees/octocat")
    ]


def test_incident_issue_opens_when_github_cannot_assign_the_commander(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """GitHub refuses a new issue whose assignee cannot be assigned in the repository with HTTP
    422. So the job checks the commander first, and on a 404 it opens the issue with no assignee
    and logs a warning that names the login and the repository: the incident issue opens also
    when the commander lost access, was renamed or was suspended (#9469). The second run finds
    the open issue with no assignee, checks the commander again and adds nobody (#9613)."""
    with caplog.at_level("WARNING", logger="devops_cli.roadmap.incident"):
        first, _ = _commander_run(web, "octocat", assignable=False)

    assert first.opened == [510]
    assert ["assignees" in issue for issue in _created_issues(web)] == [False]
    assert _assignee_requests(web) == [
        ("GET", f"{_GH_API}/repos/{_REPO}/assignees/octocat"),
        ("GET", f"{_GH_API}/repos/{_REPO}/assignees/octocat"),
    ]
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.roadmap.incident" and record.levelname == "WARNING"
    ] == [
        f"GitHub cannot assign octocat in {_REPO}: the new incident issue opens without this"
        " assignee.",
        f"GitHub cannot assign octocat in {_REPO}: the open incident issue #510 stays without"
        " this assignee.",
    ]


def test_incident_issue_without_commander_sends_no_assignees(web: WebFake) -> None:
    """With no `roadmap.incident.commander`, the issue POST holds no key `assignees` (#9469)."""
    first, _ = _commander_run(web, None)

    assert first.opened == [510]
    assert ["assignees" in issue for issue in _created_issues(web)] == [False]


_HELD = 520
_SLO_CLASS = "slo-burn:slo-3"


def _assignee_requests(web: WebFake) -> list[tuple[str, str]]:
    """The method and the URL of each assignee check and each assignee write, in order."""
    return [(req.method, req.url) for req in web.recorded if "/assignees" in req.url]


def _assignee_writes(web: WebFake) -> list[dict[str, Any]]:
    return [
        req.json
        for req in web.recorded
        if req.method == "POST" and req.url.endswith(f"/issues/{_HELD}/assignees")
    ]


def _held_issue(
    web: WebFake,
    *,
    assignees: list[str],
    commander: str | None = "octocat",
    assignable: bool = True,
    class_key: str = _SLO_CLASS,
    alertmanager: bool = True,
    body_text: str = "",
) -> tuple[Any, list[dict[str, Any]]]:
    """One open incident issue #520 of `class_key` with the logins of `assignees`, which the issue
    search finds, as #9246 was when the commander setting went live. Its comments are the comments
    that the job wrote, each made now, so the repeat guard of the store reads them (#6194).
    `GET /repos/<repo>/assignees/<commander>` answers 204 for an `assignable` commander, else 404.
    Return the settings of the job in mode `on`, and the list of alerts that Alertmanager serves,
    which a test fills before each run."""
    from devops_cli.config.settings import RoadmapIncidentConfig

    settings: dict[str, Any] = {"mode": "on"}
    alerts: list[dict[str, Any]] = []
    if alertmanager:
        settings["alertmanager_url"] = _AM_URL
        _setup_alertmanager(web, alerts)
    if commander is not None:
        settings["commander"] = commander
        _gh_answer(
            web,
            "GET",
            f"/repos/{_REPO}/assignees/{commander}",
            None,
            status=204 if assignable else 404,
        )
    issue = {
        "number": _HELD,
        "state": "open",
        "body": f"<!-- devops-incident-class -->\n<!-- devops-incident-class: {class_key} -->\n"
        f"{body_text}",
        "assignees": [{"login": login} for login in assignees],
    }
    _setup_github_base(web, search_items=[issue])
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/{_HELD}/comments", {"id": 1}, status=201)
    _gh_answer(
        web,
        "GET",
        f"/repos/{_REPO}/issues/{_HELD}/comments?per_page=100",
        lambda _req: [
            {
                "id": n,
                "body": posted["body"],
                "user": {"login": "bot"},
                "created_at": datetime.now(UTC).isoformat(),
            }
            for n, posted in enumerate(_posted_comments(web), start=1)
        ],
    )
    _gh_answer(
        web, "POST", f"/repos/{_REPO}/issues/{_HELD}/assignees", {"number": _HELD}, status=201
    )
    return RoadmapIncidentConfig.model_validate(settings), alerts


def test_open_incident_issue_with_no_assignee_gets_the_commander(web: WebFake) -> None:
    """A page of a class whose open incident issue has no assignee adds the commander to that
    issue, after the same assignee check as a new issue. GitHub then sends the commander an
    "assigned" notification, which the issues that opened before the setting never sent (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=[])
    alerts.append(_alert(minutes_ago=75))

    result = run_incident_job(_REPO, config=cfg, now=_now())

    assert (result.opened, result.commented) == ([], [_HELD])
    assert _assignee_requests(web) == [
        ("GET", f"{_GH_API}/repos/{_REPO}/assignees/octocat"),
        ("POST", f"{_GH_API}/repos/{_REPO}/issues/{_HELD}/assignees"),
    ]
    assert _assignee_writes(web) == [{"assignees": ["octocat"]}]


def test_a_repeat_of_one_episode_writes_no_comment_and_still_assigns_the_commander(
    web: WebFake,
) -> None:
    """A run before the commander setting wrote the event comment of the episode. The next run
    of the same alert has the same facts, so it writes no comment, but it still adds the
    commander to the open issue with no assignee (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=[])
    alerts.append(_alert(minutes_ago=75))
    before_the_setting = cfg.model_copy(update={"commander": None})

    run_incident_job(_REPO, config=before_the_setting, now=_now())
    run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10))

    assert len(_posted_comments(web)) == 1
    assert _assignee_writes(web) == [{"assignees": ["octocat"]}]


def test_two_episodes_of_one_class_write_two_event_comments(web: WebFake) -> None:
    """The alert of a class ends and fires again with a new `startsAt` while its incident issue
    stays open. Each episode writes one event comment that names its start, so GitHub notifies
    the assignee of each one. The repeat guard of the store reads both comments as different
    texts (#9613, #6194)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=["octocat"])
    first = _alert(minutes_ago=90)
    alerts.append(first)
    run_incident_job(_REPO, config=cfg, now=_now())
    second = _alert(minutes_ago=70)
    alerts[:] = [second]
    run_incident_job(_REPO, config=cfg, now=_now())

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert [(first["startsAt"] in text, second["startsAt"] in text) for text in texts] == [
        (True, False),
        (False, True),
    ]


def test_one_episode_of_one_class_writes_one_event_comment(web: WebFake) -> None:
    """The same alert, with the same `startsAt`, in two runs writes one event comment (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=["octocat"])
    alerts.append(_alert(minutes_ago=75))

    run_incident_job(_REPO, config=cfg, now=_now())
    run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10))

    assert len(_posted_comments(web)) == 1


def test_two_alerts_of_one_class_in_one_run_write_one_comment_for_the_newest(
    web: WebFake,
) -> None:
    """Two alerts that share one class key, such as two critical alerts with no node and no
    service, fire together. The job writes one comment for the newest start, and the next run
    with the alerts in the other order writes none: the two starts never take turns as the last
    episode of the class (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=["octocat"], class_key="alert:PodCrashLooping:cluster")
    older, newer = (
        _alert(
            alertname="PodCrashLooping",
            slo="",
            burn_rate="",
            events="",
            minutes_ago=minutes,
            extra_labels={"namespace": namespace},
        )
        for minutes, namespace in ((90, "devops"), (45, "llm"))
    )
    alerts[:] = [older, newer]
    first = run_incident_job(_REPO, config=cfg, now=_now())
    alerts[:] = [newer, older]
    run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10))

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert first.commented == [_HELD]
    assert [newer["startsAt"] in text for text in texts] == [True]


def test_an_older_alert_of_a_class_after_a_newer_one_writes_no_third_comment(
    web: WebFake,
) -> None:
    """Two alerts share one class key. The first run sees the older alert, the second run sees
    both and writes the episode of the newer one, and the third run sees the older alert again.
    Its comment repeats the first comment, so the repeat guard of the store refuses it: the
    third run writes no comment and stops with no error (#9613, #6194)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=["octocat"], class_key="alert:PodCrashLooping:cluster")
    older, newer = (
        _alert(
            alertname="PodCrashLooping",
            slo="",
            burn_rate="",
            events="",
            minutes_ago=minutes,
            extra_labels={"namespace": namespace},
        )
        for minutes, namespace in ((90, "devops"), (45, "llm"))
    )
    for minutes, firing in enumerate(([older], [older, newer], [older])):
        alerts[:] = firing
        run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10 * minutes))

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert [(older["startsAt"] in text, newer["startsAt"] in text) for text in texts] == [
        (True, False),
        (False, True),
    ]


def test_a_red_check_writes_one_event_comment_for_each_head_of_main(web: WebFake) -> None:
    """A red required check has no alert start, and the job reads it at the run time. Its episode
    is the head commit of `main`: two runs on one head write one event comment, and a new head
    that fails the check writes one more, which names the date of that commit (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, _ = _held_issue(
        web,
        assignees=["octocat"],
        class_key="red-check:Tests & Coverage",
        alertmanager=False,
    )
    failed = [{"name": "Tests & Coverage", "status": "completed", "conclusion": "failure"}]
    _gh_answer(
        web,
        "GET",
        f"/repos/{_REPO}/rules/branches/main?per_page=100",
        [
            {
                "type": "required_status_checks",
                "parameters": {"required_status_checks": [{"context": "Tests & Coverage"}]},
            }
        ],
    )
    for sha in ("abc1234", "def5678"):
        _gh_answer(
            web,
            "GET",
            f"/repos/{_REPO}/commits/{sha}/check-runs?per_page=100",
            {"check_runs": failed},
        )

    def _head(sha: str, date: str) -> None:
        _gh_answer(
            web,
            "GET",
            f"/repos/{_REPO}/branches/main",
            {"name": "main", "commit": {"sha": sha, "commit": {"committer": {"date": date}}}},
        )

    _head("abc1234", "2026-11-29T10:00:00Z")
    run_incident_job(_REPO, config=cfg, now=_now())
    run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10))
    _head("def5678", "2026-11-29T11:00:00Z")
    run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=20))

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert [("10:00:00" in text, "11:00:00" in text) for text in texts] == [
        (True, False),
        (False, True),
    ]


def test_open_incident_issue_with_an_assignee_keeps_its_assignees(web: WebFake) -> None:
    """An open incident issue that has an assignee keeps it: the job sends no assignee check and
    no assignee write (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=["hubot"])
    alerts.append(_alert(minutes_ago=75))

    result = run_incident_job(_REPO, config=cfg, now=_now())

    assert result.commented == [_HELD]
    assert _assignee_requests(web) == []


def test_open_incident_issue_stays_without_an_assignee_that_github_cannot_assign(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """GitHub answers 404 to the assignee check of the commander, so the job sends no assignee
    write and logs one warning that names the login and the repository (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=[], assignable=False)
    alerts.append(_alert(minutes_ago=75))

    with caplog.at_level("WARNING", logger="devops_cli.roadmap.incident"):
        result = run_incident_job(_REPO, config=cfg, now=_now())

    assert result.commented == [_HELD]
    assert _assignee_requests(web) == [("GET", f"{_GH_API}/repos/{_REPO}/assignees/octocat")]
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.roadmap.incident" and record.levelname == "WARNING"
    ] == [
        f"GitHub cannot assign octocat in {_REPO}: the open incident issue #{_HELD} stays without"
        " this assignee."
    ]


def test_open_incident_issue_gets_no_assignee_without_a_commander(web: WebFake) -> None:
    """With no `roadmap.incident.commander`, the job sends no assignee check and no assignee
    write to an open incident issue with no assignee (#9613)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _held_issue(web, assignees=[], commander=None)
    alerts.append(_alert(minutes_ago=75))

    result = run_incident_job(_REPO, config=cfg, now=_now())

    assert result.commented == [_HELD]
    assert _assignee_requests(web) == []


@pytest.mark.parametrize("login", ["octo/cat", "octo.cat", "", "octo cat"])
def test_commander_setting_refuses_a_value_that_is_no_login(login: str) -> None:
    """`roadmap.incident.commander` takes one GitHub login: one name segment with no dot, as
    `service.github_app.installation_ids` takes an owner (#9469)."""
    from pydantic import ValidationError

    from devops_cli.config.settings import RoadmapIncidentConfig

    with pytest.raises(ValidationError, match="commander"):
        RoadmapIncidentConfig.model_validate({"commander": login})


def test_due_table_holds_incident_and_no_incident_cluster_row() -> None:
    """The Service keeps the row `incident`, with the triggers of each repository, and has no row
    `incident_cluster`: CronJob `roadmap-incident` runs the cluster triggers outside the rounds, so
    an outage of `valkey-roadmap` cannot stop them (#9469, ADR 0069)."""
    from devops_cli.roadmap.run import DEFAULT_DUE_TABLE, JobOutcome, build_stub_table

    names = [row.name for row in DEFAULT_DUE_TABLE]
    stub = build_stub_table({"incident_cluster": lambda **_: JobOutcome()})

    assert ("incident" in names, "incident_cluster" in names) == (True, False)
    assert "incident_cluster" not in [row.name for row in stub]


def _warning_alert(
    *,
    alertname: str = "HighLatency",
    namespace: str = "web",
    node: str = "node-3",
    minutes_ago: float = 15.0,
    summary: str = "Latency p95 above 500ms",
    description: str = "Request latency exceeded 500ms for 15 minutes.",
    runbook_url: str = "https://example.com/runbook/high-latency",
) -> dict[str, Any]:
    return {
        "fingerprint": f"fp-{alertname}-{namespace}-{node}",
        "startsAt": (_now() - timedelta(minutes=minutes_ago)).isoformat(),
        "endsAt": (_now() + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {
            "alertname": alertname,
            "severity": "warning",
            "namespace": namespace,
            "node": node,
        },
        "annotations": {
            "summary": summary,
            "description": description,
            "runbook_url": runbook_url,
        },
    }


def test_warning_alert_fires_at_threshold_and_skips_silenced_short_and_watchdog() -> None:
    """An unsilenced warning alert >= 15 min emits `warning_alert`; silenced, < 15 min, and
    `Watchdog` emit nothing (#8872)."""
    from devops_cli.config.settings import RoadmapIncidentJobTriggersConfig
    from devops_cli.roadmap.incident import evaluate_alertmanager_triggers

    triggers = RoadmapIncidentJobTriggersConfig()
    fired = evaluate_alertmanager_triggers(
        [_warning_alert(minutes_ago=15.0)],
        [],
        triggers,
        now=_now(),
    )
    assert len(fired) == 1
    assert fired[0].incident_class == "warning_alert"
    assert "HighLatency" in fired[0].class_key
    assert "web" in fired[0].class_key
    assert "node-3" in fired[0].class_key

    silences = [
        {
            "status": {"state": "active"},
            "matchers": [{"name": "alertname", "value": "SilencedWarn", "isRegex": False}],
        }
    ]
    skipped = evaluate_alertmanager_triggers(
        [
            _warning_alert(alertname="SilencedWarn", minutes_ago=30.0),
            _warning_alert(alertname="ShortWarn", minutes_ago=14.0),
            _warning_alert(alertname="Watchdog", minutes_ago=30.0),
        ],
        silences,
        triggers,
        now=_now(),
    )
    assert skipped == []


def test_warning_alert_plan_mode_logs_info_for_each_signal(
    web: WebFake, caplog: pytest.LogCaptureFixture
) -> None:
    """Mode `plan` logs one INFO line per planned signal with its class and key (#8872)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import run_incident_job

    _setup_alertmanager(
        web,
        [
            _warning_alert(
                alertname="HighLatency", namespace="web", node="node-1", minutes_ago=20.0
            ),
            _warning_alert(
                alertname="DiskFilling", namespace="storage", node="node-2", minutes_ago=25.0
            ),
        ],
    )
    cfg = RoadmapIncidentConfig.model_validate({"mode": "plan", "alertmanager_url": _AM_URL})

    with caplog.at_level("INFO", logger="devops_cli.roadmap.incident"):
        result = run_incident_job(
            _REPO,
            config=cfg,
            now=_now(),
            include_repo_triggers=False,
            include_slo_triggers=False,
        )

    assert len(result.planned_signals) == 2
    assert result.opened == []
    info_lines = [
        record.getMessage()
        for record in caplog.records
        if record.name == "devops_cli.roadmap.incident" and record.levelname == "INFO"
    ]
    assert len(info_lines) == 2
    for line, signal in zip(info_lines, result.planned_signals, strict=True):
        assert "warning_alert" in line
        assert signal.class_key in line


@pytest.mark.parametrize(
    ("outage", "status_code", "hint"),
    [
        ("refused", None, "make sure that roadmap.incident.alertmanager_url is correct"),
        ("unavailable", 503, "The service is not ready"),
    ],
    ids=["refused", "503"],
)
@pytest.mark.parametrize(
    ("read", "failing_path"),
    [
        ("silences", "/api/v2/silences"),
        ("state", "/api/v2/alerts"),
        ("state", "/api/v2/silences"),
    ],
    ids=["silences", "state-alerts", "state-silences"],
)
def test_an_alertmanager_read_that_fails_raises_the_service_request_error(
    web: WebFake, read: str, failing_path: str, outage: str, status_code: int | None, hint: str
) -> None:
    """A refused connection or a 5xx reply raises `ServiceRequestError` that names the service, the
    attempts and a hint (the setting of the address for a refused connection), so a caller that
    catches `DevOpsCLIError` keeps going and no raw httpx2 error leaves the read (#10054, #10172)."""
    from devops_cli.exceptions import ServiceRequestError
    from devops_cli.roadmap.incident import fetch_alertmanager_silences, fetch_alertmanager_state

    def _alertmanager(request: httpx2.Request) -> httpx2.Response:
        if request.url.path != failing_path:
            return httpx2.Response(200, json=[])
        if outage == "refused":
            raise httpx2.ConnectError("Connection refused", request=request)
        return httpx2.Response(503)

    web.serve(_alertmanager)

    with pytest.raises(ServiceRequestError) as raised:
        if read == "silences":
            fetch_alertmanager_silences(_AM_URL)
        else:
            fetch_alertmanager_state(_AM_URL)

    error = raised.value
    assert (error.error_code, error.exit_code) == ("SERVICE_REQUEST_ERROR", 1)
    assert (error.service, error.status_code, error.attempts) == ("Alertmanager", status_code, 1)
    assert hint in error.message


_JOB_CLASS = "warning:KubeJobFailed:ns=devops"


def _job_alert(job_name: str, *, minutes_ago: float = 30.0) -> dict[str, Any]:
    """A `KubeJobFailed` warning alert of the Job `job_name` in namespace `devops`."""
    return {
        "fingerprint": f"fp-{job_name}",
        "startsAt": (_now() - timedelta(minutes=minutes_ago)).isoformat(),
        "endsAt": (_now() + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": {
            "alertname": "KubeJobFailed",
            "severity": "warning",
            "namespace": "devops",
            "job_name": job_name,
        },
        "annotations": {"summary": "Job failed"},
    }


def _warning_ticket(web: WebFake, *named: str) -> tuple[Any, list[dict[str, Any]]]:
    """An open warning ticket #520 of `_JOB_CLASS` whose body names the Jobs `named`."""
    labels = "".join(f"Labels: {{'job_name': '{name}'}}\n" for name in named)
    return _held_issue(web, assignees=["octocat"], class_key=_JOB_CLASS, body_text=labels)


def test_the_job_name_label_is_allowlisted() -> None:
    """A `KubeJobFailed` alert names its Job object (#10359)."""
    from devops_cli.roadmap.incident import allowlisted_alert_labels

    labels = {"alertname": "KubeJobFailed", "job_name": "backup-496fd-0", "pod": "p"}

    assert allowlisted_alert_labels(labels) == {
        "alertname": "KubeJobFailed",
        "job_name": "backup-496fd-0",
    }


def test_a_new_warning_object_gets_one_comment_on_the_open_ticket(web: WebFake) -> None:
    """The ticket names Job A. Alerts for A and B are active, so the job writes one comment,
    for B, and a second run writes none (#10359)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _warning_ticket(web, "job-a")
    alerts.extend([_job_alert("job-a"), _job_alert("job-b")])

    first = run_incident_job(_REPO, config=cfg, now=_now())
    second = run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10))

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert (first.commented, second.commented, len(texts), "job-b" in texts[0]) == (
        [_HELD],
        [],
        1,
        True,
    )


def test_a_new_episode_of_a_known_warning_object_gets_no_comment(web: WebFake) -> None:
    """Job B has a comment. It fires again with a later `startsAt`, so the job writes nothing
    more (#10359)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _warning_ticket(web, "job-a")
    alerts.append(_job_alert("job-b", minutes_ago=90))
    run_incident_job(_REPO, config=cfg, now=_now())
    alerts[:] = [_job_alert("job-b", minutes_ago=40)]
    run_incident_job(_REPO, config=cfg, now=_now() + timedelta(minutes=10))

    assert len(_posted_comments(web)) == 1


def test_two_new_warning_objects_in_one_run_get_two_comments(web: WebFake) -> None:
    """The ticket names Job A. Jobs B and C are new, so the job writes one comment for each
    (#10359)."""
    from devops_cli.roadmap.incident import run_incident_job

    cfg, alerts = _warning_ticket(web, "job-a")
    alerts.extend([_job_alert("job-a"), _job_alert("job-b"), _job_alert("job-c")])

    run_incident_job(_REPO, config=cfg, now=_now())

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert sorted(("job-b" in text, "job-c" in text) for text in texts) == [
        (False, True),
        (True, False),
    ]


_STORAGE_CLASS = "warning:KubePersistentVolumeFillingUp:ns=devops"


def _storage_alert(
    claim: str,
    *,
    resource: str = "space",
    mountpoint: str | None = None,
    minutes_ago: float = 30.0,
) -> dict[str, Any]:
    """A storage warning alert for `claim` in namespace `devops` (#11171)."""
    labels = {
        "alertname": "KubePersistentVolumeFillingUp",
        "severity": "warning",
        "namespace": "devops",
        "persistentvolumeclaim": claim,
        "resource": resource,
    }
    if mountpoint is not None:
        labels["mountpoint"] = mountpoint
    return {
        "fingerprint": f"fp-{claim}-{resource}",
        "startsAt": (_now() - timedelta(minutes=minutes_ago)).isoformat(),
        "endsAt": (_now() + timedelta(hours=1)).isoformat(),
        "status": {"state": "active", "silencedBy": [], "inhibitedBy": []},
        "labels": labels,
        "annotations": {"summary": "Volume is filling up"},
    }


def test_storage_labels_allowlist_claim_and_resource_not_mountpoint() -> None:
    """`persistentvolumeclaim` and `resource` are allowlisted; `mountpoint` stays out because
    `sanitize_public_text` keeps device paths (#11171)."""
    from devops_cli.roadmap.incident import allowlisted_alert_labels

    labels = {
        "alertname": "KubePersistentVolumeFillingUp",
        "namespace": "devops",
        "persistentvolumeclaim": "data-0",
        "resource": "space",
        "mountpoint": "/var/lib/kubelet/pods/abc/volumes/pv-1",
    }

    assert allowlisted_alert_labels(labels) == {
        "alertname": "KubePersistentVolumeFillingUp",
        "namespace": "devops",
        "persistentvolumeclaim": "data-0",
        "resource": "space",
    }


def test_storage_label_masks_private_host_and_drops_mountpoint_device_path() -> None:
    """Private host names are masked and device paths in `mountpoint` do not reach the output
    (#11171)."""
    from devops_cli.roadmap.incident import allowlisted_alert_labels

    labels = {
        "alertname": "KubePersistentVolumeFillingUp",
        "persistentvolumeclaim": "claim-on-node-1.home.arpa",
        "mountpoint": "/dev/sda1",
    }

    safe = allowlisted_alert_labels(labels)
    assert "node-1.home.arpa" not in str(safe)
    assert "/dev/sda1" not in str(safe)
    assert "mountpoint" not in safe


def test_two_claims_in_one_namespace_name_the_second_in_a_comment(web: WebFake) -> None:
    """An open ticket names claim-a; claim-b gets one comment with the same class key (#11171)."""
    from devops_cli.roadmap.incident import run_incident_job

    body = "Labels: {'persistentvolumeclaim': 'claim-a', 'resource': 'space'}\n"
    cfg, alerts = _held_issue(web, assignees=["octocat"], class_key=_STORAGE_CLASS, body_text=body)
    alerts.extend([_storage_alert("claim-a"), _storage_alert("claim-b")])

    result = run_incident_job(_REPO, config=cfg, now=_now())

    texts = [comment["body"] for comment in _posted_comments(web)]
    assert (result.opened, result.commented, len(texts)) == ([], [_HELD], 1)
    assert "claim-b" in texts[0]
    assert _STORAGE_CLASS in texts[0]


def test_space_and_inode_alerts_of_one_claim_share_one_ticket_and_name_both(web: WebFake) -> None:
    """Space and inode warnings for one claim open one ticket and comment the second resource
    (#11171)."""
    from devops_cli.config.settings import RoadmapIncidentConfig
    from devops_cli.roadmap.incident import evaluate_alertmanager_triggers, run_incident_job

    cfg = RoadmapIncidentConfig.model_validate(
        {"mode": "on", "alertmanager_url": _AM_URL, "env_tree_repo": _ENV_REPO}
    )
    space = _storage_alert("claim-a", resource="space", minutes_ago=60.0)
    inodes = _storage_alert("claim-a", resource="inodes", minutes_ago=30.0)

    signals = evaluate_alertmanager_triggers([space, inodes], [], cfg.triggers, now=_now())
    assert {s.class_key for s in signals} == {_STORAGE_CLASS}

    _setup_alertmanager(web, [space, inodes])
    _setup_github_base(web)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues", {"number": 521}, status=201)
    _gh_answer(web, "POST", f"/repos/{_REPO}/issues/521/comments", {"id": 1}, status=201)
    _gh_answer(web, "GET", f"/repos/{_REPO}/issues/521/comments", [])
    result = run_incident_job(_REPO, config=cfg, now=_now())

    created = _created_issues(web)
    texts = [comment["body"] for comment in _posted_comments(web)]
    assert result.opened == [521]
    assert len(created) == 1
    combined = created[0]["body"] + "\n" + "\n".join(texts)
    assert "space" in combined
    assert "inodes" in combined
    assert "claim-a" in combined
