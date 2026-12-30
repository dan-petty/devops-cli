"""The roadmap step `release-check`: mark each release as passed or not after it runs live
(#12179).

CronJob `roadmap-release-check` runs `devops roadmap step release-check --confirm` two times each
hour. The step reads the GitHub deployments that Argo CD writes, finds the release whose 30 minutes
ended last, and reads its logs from Loki and its metrics from Prometheus (`release_check`).

In mode `on` with `--confirm`, a release that passes gets one line in its GitHub release, and a
release that fails or has no data gets one issue in `roadmap.incident.issue_repo`. A second run of
the same release writes nothing. The step blocks, reverts and deploys nothing. Mode `plan` prints
the result and writes nothing, and mode `off` sends no request.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS,
    CONST_ROADMAP_RELEASE_CHECK_DEPLOYMENTS,
    CONST_ROADMAP_RELEASE_CHECK_ENVIRONMENT,
    CONST_ROADMAP_RELEASE_CHECK_MARKER,
    CONST_ROADMAP_RELEASE_CHECK_PROMETHEUS_TIMEOUT_SECONDS,
    CONST_ROADMAP_RELEASE_CHECK_TAGS,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import token_permissions_scope
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.github.session import get_github_session
from devops_cli.http.egress import EgressLevel
from devops_cli.k8s.logql import query_loki_metrics, resolve_loki_url
from devops_cli.lang import MESSAGES
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.prometheus.client import PrometheusClient, PrometheusContentTypeError
from devops_cli.roadmap.incident import raise_incident_alarm
from devops_cli.roadmap.release_check import (
    CheckOutcome,
    CheckResult,
    CheckSource,
    LiveCheck,
    LiveRelease,
    due_release,
    issue_body,
    issue_marker,
    issue_title,
    live_checks,
    outcome_of,
    verdict,
    with_pass_line,
)
from devops_cli.roadmap.release_roll import publishes_release_images
from devops_cli.roadmap.request_plan import planned_session_read
from devops_cli.roadmap.steps.incident import alert_issue_repository

if TYPE_CHECKING:
    from devops_cli.config.defaults import RowMode
    from devops_cli.github.session import GitHubSession

_IDLE: Final[str] = "idle"
_REPLACED: Final[str] = "replaced"
_SEARCH_MARKER: Final[str] = CONST_ROADMAP_RELEASE_CHECK_MARKER.removeprefix("<!-- ").removesuffix(
    " -->"
)
_ISSUE_LABELS: Final[tuple[str, ...]] = (
    "type/bug",
    "scope/monitoring",
    "status/new",
    "priority/p2-medium",
)


@dataclass(frozen=True)
class ReleaseCheckResult:
    """What one run or dry run of the step did. `result` is `idle` when no release is due,
    `replaced` when a newer release came within the window, else the result of the checks."""

    mode: RowMode
    writes: bool = False
    release: str | None = None
    result: str = _IDLE
    checks: tuple[CheckOutcome, ...] = ()
    marked: bool = False
    issue: str | None = None
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()

    def to_json(self) -> str:
        """One JSON line: the mode, the release, its result, each check, and what the run wrote."""
        return json.dumps(
            {
                "mode": self.mode,
                "writes": self.writes,
                "release": self.release,
                "result": self.result,
                "checks": [check.as_dict() for check in self.checks],
                "marked": self.marked,
                "issue": self.issue,
            },
            sort_keys=True,
        )


def release_repository() -> str:
    """The repository of `service.repos` that publishes the images of the Service. Raises
    `ConfigurationError` when none does."""
    for repo in load_settings().service.repos:
        if publishes_release_images(repo):
            return repo
    raise ConfigurationError(MESSAGES.roadmap.release_check_no_repository, key="service.repos")


def run_release_check(
    repo: str,
    *,
    loki_url: str | None = None,
    prometheus_url: str | None = None,
    confirm: bool = False,
    now: datetime | None = None,
) -> ReleaseCheckResult:
    """Check the release of `repo` that is due, and write its result in mode `on` with `confirm`.
    A failed read raises, so the Job of the CronJob fails and the next run tries again."""
    settings = load_settings()
    config = settings.roadmap.release_check
    if config.mode == "off":
        return ReleaseCheckResult(mode=config.mode)
    if config.mode == "on" and config.max_error_lines is None:
        raise ConfigurationError(
            MESSAGES.roadmap.release_check_no_limit, key="roadmap.release_check.max_error_lines"
        )
    writes = config.mode == "on" and confirm
    issue_repo = alert_issue_repository(None) or repo
    loki, prometheus = _endpoints(loki_url, prometheus_url)
    with token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS):
        session = get_github_session()
        release = due_release(
            session.rest("GET", _deployments_path(repo)),
            session.rest("GET", _tags_path(repo)),
            now=now or datetime.now(UTC),
        )
        if release is None:
            return ReleaseCheckResult(mode=config.mode, writes=writes)
        if release.replaced:
            return ReleaseCheckResult(
                mode=config.mode, writes=writes, release=release.tag, result=_REPLACED
            )
        checks = live_checks(
            release, settings.service.repos, max_error_lines=config.max_error_lines
        )
        outcomes = _read(checks, release, loki_url=loki, prometheus_url=prometheus)
        result = verdict(outcomes)
        marked, issue = False, None
        if writes and result is CheckResult.PASSED:
            marked = _mark_release(session, repo, release)
        elif writes:
            issue = _raise_issue(session, issue_repo, release, outcomes, result)
    return ReleaseCheckResult(
        mode=config.mode,
        writes=writes,
        release=release.tag,
        result=result.value,
        checks=outcomes,
        marked=marked,
        issue=issue,
    )


def dry_run_release_check(
    repo: str, *, loki_url: str | None = None, prometheus_url: str | None = None
) -> ReleaseCheckResult:
    """The requests that a run of the step sends, and the writes that `--confirm` adds in mode
    `on`, with no request sent."""
    config = load_settings().roadmap.release_check
    if config.mode == "off":
        return ReleaseCheckResult(mode=config.mode)
    loki, prometheus = _endpoints(loki_url, prometheus_url)
    issue_repo = alert_issue_repository(None) or repo
    return ReleaseCheckResult(
        mode=config.mode,
        requests=_planned_reads(repo, issue_repo, loki, prometheus),
        write_requests=_planned_writes(repo, issue_repo) if config.mode == "on" else (),
    )


def _endpoints(loki_url: str | None, prometheus_url: str | None) -> tuple[str, str]:
    """The base URLs of Loki and of Prometheus: the option, else the setting."""
    prometheus = prometheus_url or load_settings().prometheus.url
    if not prometheus:
        raise ConfigurationError(MESSAGES.roadmap.release_check_no_prometheus, key="prometheus.url")
    return resolve_loki_url(loki_url), prometheus


def _deployments_path(repo: str) -> str:
    return (
        f"/repos/{repo}/deployments?environment={CONST_ROADMAP_RELEASE_CHECK_ENVIRONMENT}"
        f"&per_page={CONST_ROADMAP_RELEASE_CHECK_DEPLOYMENTS}"
    )


def _tags_path(repo: str) -> str:
    return f"/repos/{repo}/tags?per_page={CONST_ROADMAP_RELEASE_CHECK_TAGS}"


def _read(
    checks: Sequence[LiveCheck], release: LiveRelease, *, loki_url: str, prometheus_url: str
) -> tuple[CheckOutcome, ...]:
    """The outcome of each check at the end of the window of `release`, in the order of
    `checks`."""
    at = str(int(release.window_end.timestamp()))
    metrics = [check for check in checks if check.source is CheckSource.PROMETHEUS]
    logs = [check for check in checks if check.source is CheckSource.LOKI]
    answers = _query_prometheus([check.query for check in metrics], prometheus_url, at=at)
    answers += query_loki_metrics([check.query for check in logs], loki_url, at=at)
    found = {
        check.name: outcome_of(check, answer.series)
        for check, answer in zip([*metrics, *logs], answers, strict=True)
    }
    return tuple(found[check.name] for check in checks)


def _query_prometheus(
    queries: Sequence[str], prometheus_url: str, *, at: str
) -> list[PrometheusQueryResult]:
    try:
        with PrometheusClient(
            prometheus_url,
            EgressLevel.PRIVATE,
            timeout=CONST_ROADMAP_RELEASE_CHECK_PROMETHEUS_TIMEOUT_SECONDS,
        ) as client:
            return [
                PrometheusQueryResult.from_instant_response(client.query(query, at=at))
                for query in queries
            ]
    except PrometheusContentTypeError as exc:
        raise ConfigurationError(f"prometheus.url: {exc}", key="prometheus.url") from exc


def _mark_release(session: GitHubSession, repo: str, release: LiveRelease) -> bool:
    """Add the line of a passed check to the GitHub release. False when the release has it."""
    found: Any = session.rest("GET", f"/repos/{repo}/releases/tags/{release.tag}")
    body = with_pass_line(str(found.get("body") or ""), release)
    if body is None:
        return False
    session.rest("PATCH", f"/repos/{repo}/releases/{found['id']}", body={"body": body})
    return True


def _raise_issue(
    session: GitHubSession,
    issue_repo: str,
    release: LiveRelease,
    outcomes: Sequence[CheckOutcome],
    result: CheckResult,
) -> str:
    """The issue of `release`, as `owner/name#<number>`. A release gets one issue: a later run finds
    it, open or closed, and writes nothing."""
    alarm = raise_incident_alarm(
        session.client,
        issue_repo,
        search_marker=_SEARCH_MARKER,
        marker=issue_marker(release),
        title=issue_title(release, result),
        body=lambda: issue_body(release, outcomes),
        repeat_comment="",
        labels=_ISSUE_LABELS,
        post_repeat_comment=False,
        file_once=True,
    )
    return f"{alarm.repo}#{alarm.number}"


def _planned_reads(
    repo: str, issue_repo: str, loki_url: str, prometheus_url: str
) -> tuple[PlannedRequest, ...]:
    read = f"HTTP {MESSAGES.roadmap.intake_request_read}"
    due = "a release ended its window in the last hour, and no newer one replaced it"
    return (
        planned_session_read(_deployments_path(repo), f"live deployments of {repo}"),
        planned_session_read(_tags_path(repo), f"tags of {repo}"),
        PlannedRequest(
            method=read,
            target="Prometheus: images, restarts, metrics, sweeps and alerts of the release",
            argv=("GET", f"{prometheus_url.rstrip('/')}/api/v1/query"),
            condition=due,
            repeat="for each check",
        ),
        PlannedRequest(
            method=read,
            target="Loki: the log lines and the error lines of the release",
            argv=("GET", f"{loki_url.rstrip('/')}/loki/api/v1/query"),
            condition=due,
            repeat="for each check",
        ),
        planned_session_read(
            f"/repos/{repo}/releases/tags/<tag>",
            "the GitHub release",
            condition="`--confirm` in mode `on`, and the release passes",
        ),
        planned_session_read(
            f"/search/issues?q={_SEARCH_MARKER}",
            f"live check issues of {issue_repo}",
            condition="`--confirm` in mode `on`, and the release does not pass",
        ),
    )


def _planned_writes(repo: str, issue_repo: str) -> tuple[PlannedRequest, ...]:
    write = f"REST {MESSAGES.roadmap.intake_request_write}"
    return (
        PlannedRequest(
            method=write,
            target="the line of a passed check in the GitHub release",
            argv=("PATCH", f"{CONST_URL_GITHUB_API_BASE}/repos/{repo}/releases/<id>"),
            condition="the release passes and its body does not have the line",
        ),
        PlannedRequest(
            method=write,
            target=f"new live check issue in {issue_repo}",
            argv=("POST", f"{CONST_URL_GITHUB_API_BASE}/repos/{issue_repo}/issues"),
            condition="the release does not pass and no issue names it",
        ),
    )
