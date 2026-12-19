"""The roadmap step `incident`: evaluate the Alertmanager triggers of the cluster outside the
rounds of the Service (#9469, ADR 0069).

CronJob `roadmap-incident` runs `devops roadmap step incident --confirm` every 10 minutes. The step
reads the active alerts and the silences of Alertmanager, and files or comments on the incident
issue of each signal in the first repository of `service.repos` (`run_incident_job`). It
evaluates no repository trigger and no SLO-budget trigger: the Service row `incident` keeps them.

A Sloth `page` alert files an incident only when the events of its SLO window reach `min_events`
and its error query counts two or more over `burn_rate_hours` (#10320, #10343). The step counts
them with the queries of the spec in `--slo-dir`, which it sends to `prometheus.url`, and it reads Prometheus only while
such an alert fires.

The step reads no key of `valkey-roadmap` and installs no shared request window: a missing
sentinel, a store that is down or a Service that crash-loops cannot stop it. The GitHub session
of the process paces its requests with its own limiter. Mode `roadmap.incident.mode` decides
whether the step writes, and `--confirm` only lets mode `on` write; without it, the step plans.
Mode `off` sends no request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from devops_cli.config.constants import (
    CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.config.settings import load_settings
from devops_cli.core.process import token_permissions_scope
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.incident import run_incident_job
from devops_cli.roadmap.request_plan import planned_session_read

if TYPE_CHECKING:
    from devops_cli.config.defaults import RowMode
    from devops_cli.config.settings import RoadmapIncidentConfig


@dataclass(frozen=True)
class IncidentStepResult:
    """What one run or dry run of the incident step did for one repository."""

    repo: str
    mode: RowMode
    writes: bool = False
    signals: tuple[str, ...] = ()
    opened: tuple[int, ...] = ()
    commented: tuple[int, ...] = ()
    closed: tuple[int, ...] = ()
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()

    def to_json(self) -> str:
        """One JSON line: the repository, the mode, whether the run could write, the class key of
        each signal, and the issues that the run opened, commented on or closed."""
        return json.dumps(
            {
                "repo": self.repo,
                "mode": self.mode,
                "writes": self.writes,
                "signals": list(self.signals),
                "opened": list(self.opened),
                "commented": list(self.commented),
                "closed": list(self.closed),
            },
            sort_keys=True,
        )


def incident_repository(repo: str | None) -> str | None:
    """`repo`, else the first repository of `service.repos`, where the Service row
    `incident_cluster` filed the cluster alerts before #9469; None when neither names one."""
    if repo:
        return repo
    repos = load_settings().service.repos
    return repos[0] if repos else None


def run_incident_step(
    repo: str,
    *,
    confirm: bool = False,
    now: datetime | None = None,
    slo_dir: Path | None = None,
) -> IncidentStepResult:
    """Evaluate the Alertmanager triggers and file or comment on their incident issues in `repo`.

    The step writes only in mode `on` with `confirm`; in mode `on` without it, the triggers run in
    mode `plan`. A failed Alertmanager read raises, so the Job of the CronJob fails. A failed event
    count raises after the other signals are filed.
    """
    settings = load_settings()
    config = settings.roadmap.incident
    if config.mode == "off":
        return IncidentStepResult(repo=repo, mode=config.mode)
    writes = config.mode == "on" and confirm
    run_config = config if writes else config.model_copy(update={"mode": "plan"})
    with token_permissions_scope(CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS):
        result = run_incident_job(
            repo,
            config=run_config,
            now=now,
            include_repo_triggers=False,
            include_slo_triggers=False,
            prometheus_url=settings.prometheus.url,
            slo_dir=slo_dir,
        )
    return IncidentStepResult(
        repo=repo,
        mode=config.mode,
        writes=writes,
        signals=tuple(signal.class_key for signal in result.planned_signals),
        opened=tuple(result.opened or ()),
        commented=tuple(result.commented or ()),
        closed=tuple(result.closed or ()),
    )


def dry_run_incident_step(repo: str) -> IncidentStepResult:
    """The requests that a run of the step sends, and the writes that `--confirm` adds in mode
    `on`, with no request sent. In mode `plan`, `--confirm` adds no write."""
    settings = load_settings()
    config = settings.roadmap.incident
    if config.mode == "off":
        return IncidentStepResult(repo=repo, mode=config.mode)
    return IncidentStepResult(
        repo=repo,
        mode=config.mode,
        requests=_planned_reads(repo, config, settings.prometheus.url),
        write_requests=_planned_writes(repo, config) if config.mode == "on" else (),
    )


def _planned_reads(
    repo: str, config: RoadmapIncidentConfig, prometheus_url: str | None
) -> tuple[PlannedRequest, ...]:
    """The two Alertmanager reads of each run, the event count of a Sloth page alert from
    Prometheus (#10320), then the GitHub reads of a run with a signal, and
    the assignee check of `roadmap.incident.commander` before each new incident issue and before
    the assignee write on an open incident issue with no assignee (#9613)."""
    texts = MESSAGES.roadmap
    read = f"HTTP {texts.intake_request_read}"
    reads: list[PlannedRequest] = []
    if config.alertmanager_url:
        base = config.alertmanager_url.rstrip("/")
        reads.extend(
            (
                PlannedRequest(
                    method=read,
                    target="Alertmanager active alerts",
                    argv=(
                        "GET",
                        f"{base}/api/v2/alerts?active=true&silenced=false&inhibited=false",
                    ),
                ),
                PlannedRequest(
                    method=read,
                    target="Alertmanager silences",
                    argv=("GET", f"{base}/api/v2/silences"),
                ),
            )
        )
    if config.alertmanager_url and prometheus_url:
        reads.append(
            PlannedRequest(
                method=read,
                target=(
                    "Prometheus counts of a Sloth SLO: the events of its window, then its error"
                    " query over `burn_rate_hours`"
                ),
                argv=("GET", f"{prometheus_url.rstrip('/')}/api/v1/query"),
                condition=(
                    "an unsilenced Sloth `page` alert fires for"
                    " `roadmap.incident.triggers.burn_rate_hours` or more"
                ),
                repeat="up to 2 for each SLO",
            )
        )
    # A run without `--confirm`, or in mode `plan`, returns before these reads.
    signal = "`--confirm` in mode `on`, and a trigger fires"
    reads.append(
        planned_session_read(
            f"/repos/{repo}/releases?per_page=5", f"releases of {repo}", condition=signal
        )
    )
    if config.env_tree_repo:
        reads.append(
            planned_session_read(
                f"/repos/{config.env_tree_repo}/commits?path=k8s&per_page=5",
                f"k8s/ commits of {config.env_tree_repo}",
                condition=signal,
            )
        )
    reads.append(
        planned_session_read(
            "/repos/<repo of the alert>",
            "whether the repository of a Sloth page alert is public",
            condition="`--confirm` in mode `on`, and a page alert with a `repo` label files",
            repeat="for each repository",
        )
    )
    reads.append(
        planned_session_read(
            "/search/issues?q=devops-incident-class",
            f"incident issues of {repo}",
            condition=signal,
            repeat="for each signal",
        )
    )
    reads.append(
        planned_session_read(
            f"/repos/{repo}/issues/<number>/comments?per_page=100",
            "comments of the open incident issue",
            condition="an open issue holds the class marker of the signal",
            repeat="for each signal",
        )
    )
    if config.commander:
        reads.append(
            planned_session_read(
                f"/repos/{repo}/assignees/{config.commander}",
                "whether GitHub can assign the incident commander",
                condition=(
                    "`--confirm` in mode `on`, and no open issue holds the class marker or the"
                    " open issue has no assignee"
                ),
                repeat="for each signal",
            )
        )
    return tuple(reads)


def _planned_writes(repo: str, config: RoadmapIncidentConfig) -> tuple[PlannedRequest, ...]:
    """The writes of a run in mode `on` with `--confirm`: a new issue, or one comment on the open
    issue of the signal, and the commander as the assignee of an open issue with no assignee."""
    write = f"REST {MESSAGES.roadmap.intake_request_write}"
    assignee = (
        (
            PlannedRequest(
                method=write,
                target="the incident commander as the assignee of the open incident issue",
                argv=(
                    "POST",
                    f"{CONST_URL_GITHUB_API_BASE}/repos/{repo}/issues/<number>/assignees",
                ),
                condition=(
                    "an open issue holds the class marker, the open issue has no assignee, and"
                    " GitHub can assign the commander"
                ),
                repeat="for each signal",
            ),
        )
        if config.commander
        else ()
    )
    return (
        *assignee,
        PlannedRequest(
            method=write,
            target=f"new incident issue in {repo}",
            argv=("POST", f"{CONST_URL_GITHUB_API_BASE}/repos/{repo}/issues"),
            condition="no open issue holds the class marker of the signal",
            repeat="for each signal",
        ),
        PlannedRequest(
            method=write,
            target="comment on the open incident issue",
            argv=("POST", f"{CONST_URL_GITHUB_API_BASE}/repos/{repo}/issues/<number>/comments"),
            condition=(
                "an open issue holds the class marker and the comment is new: a new episode of"
                " the class"
            ),
            repeat="for each signal",
        ),
    )
