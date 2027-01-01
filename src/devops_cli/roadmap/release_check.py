"""The live check of a release: what its logs and metrics say 30 minutes after it goes live
(#12179).

Argo CD records each deployment of the Application as a GitHub deployment whose commit is the
commit of the release tag. `due_release` finds the deployment whose window ended last, and
`live_checks` gives the queries of its check. Each query reads the end of the window, not the time
of the run, so a later run of the same release gives the same answer.

A check has one of three results: `passed`, `failed`, or `no_data` when its series is absent. The
release passes only when each check passes, so an absent series never reads as a good release.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Final

from pydantic import BaseModel, TypeAdapter

from devops_cli.config.constants import (
    CONST_ROADMAP_RELEASE_CHECK_DUE_MINUTES,
    CONST_ROADMAP_RELEASE_CHECK_MARKER,
    CONST_ROADMAP_RELEASE_CHECK_WINDOW_MINUTES,
    CONST_SERVICE_METRIC_BUDGET_LIMIT,
)
from devops_cli.github.repo_ref import RepoRef
from devops_cli.lang import MESSAGES
from devops_cli.models.prometheus import PrometheusSeries

WINDOW: Final[timedelta] = timedelta(minutes=CONST_ROADMAP_RELEASE_CHECK_WINDOW_MINUTES)
_DUE: Final[timedelta] = timedelta(minutes=CONST_ROADMAP_RELEASE_CHECK_DUE_MINUTES)
_NAMESPACE: Final[str] = 'namespace="devops"'
_ERROR_LEVELS: Final[str] = "error|critical|fatal"
# The alert rules of this product (k8s/devops/monitoring/prometheus-rules-values.yaml). Many of them
# aggregate the namespace away, so the name selects them. The spend and budget rules stay out: a
# release does not change them within 30 minutes.
_PRODUCT_ALERTS: Final[str] = (
    "(ArgoWorkflow|BrainMcp|BrainTask|DevopsCommand|McpServer|Roadmap(Job|Service|Sweep)).*"
)


class CheckResult(StrEnum):
    """The result of one check, and of the release as a whole."""

    PASSED = "passed"
    FAILED = "failed"
    NO_DATA = "no_data"


class CheckSource(StrEnum):
    """The store that answers the query of a check."""

    PROMETHEUS = "prometheus"
    LOKI = "loki"


@dataclass(frozen=True)
class LiveCheck:
    """One check: its name, the store and the query it reads, and the rule that reads the answer.
    The rule gets a series list that is not empty."""

    name: str
    source: CheckSource
    query: str
    judge: Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]


@dataclass(frozen=True)
class CheckOutcome:
    """What one check found. `detail` names the measured value and holds no name of a host, a
    repository or a log line, because an issue shows it."""

    name: str
    result: CheckResult
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"name": self.name, "result": self.result.value, "detail": self.detail}


@dataclass(frozen=True)
class LiveRelease:
    """A release that went live at `live_at`, and whether a newer one took its place before its
    window ended."""

    tag: str
    live_at: datetime
    replaced: bool = False

    @property
    def version(self) -> str:
        return self.tag.removeprefix("v")

    @property
    def window_end(self) -> datetime:
        return self.live_at + WINDOW


class _Deployment(BaseModel):
    sha: str
    created_at: datetime


class _TagCommit(BaseModel):
    sha: str


class _Tag(BaseModel):
    name: str
    commit: _TagCommit


_DEPLOYMENTS: Final = TypeAdapter(list[_Deployment])
_TAGS: Final = TypeAdapter(list[_Tag])


def due_release(deployments: Any, tags: Any, *, now: datetime) -> LiveRelease | None:
    """The release whose window ended last, at most `CONST_ROADMAP_RELEASE_CHECK_DUE_MINUTES`
    before `now`; None when no window ended in that time, or when no tag names the commit.

    `deployments` and `tags` are the answers of GitHub. A second deployment of the same commit, such
    as a sync of a changed setting, starts no new window.
    """
    tag_of = {tag.commit.sha: tag.name for tag in _TAGS.validate_python(tags)}
    starts: list[_Deployment] = []
    for deployment in sorted(
        _DEPLOYMENTS.validate_python(deployments), key=lambda item: item.created_at
    ):
        if not starts or starts[-1].sha != deployment.sha:
            starts.append(deployment)
    for index in range(len(starts) - 1, -1, -1):
        start = starts[index]
        window_end = start.created_at + WINDOW
        if window_end > now:
            continue
        if now - window_end > _DUE or start.sha not in tag_of:
            return None
        newer = starts[index + 1] if index + 1 < len(starts) else None
        return LiveRelease(
            tag=tag_of[start.sha],
            live_at=start.created_at.astimezone(UTC),
            replaced=newer is not None and newer.created_at < window_end,
        )
    return None


def live_checks(
    release: LiveRelease, repos: Sequence[str], *, max_error_lines: int | None
) -> tuple[LiveCheck, ...]:
    """The checks of `release`, in the order of a report. `repos` are the repositories that each
    get a complete sweep, and `max_error_lines` is the limit of the error lines of the window."""
    minutes = CONST_ROADMAP_RELEASE_CHECK_WINDOW_MINUTES
    window = f"[{minutes}m]"
    # The end of the window, so a line of a pod of the release before does not count.
    settled = f"[{minutes // 2}m]"
    pinned = rf'image_spec=~".+:{re.escape(release.tag)}(@.+)?"'.replace("\\", "\\\\")
    running = f"kube_pod_container_info{{{_NAMESPACE}, {pinned}}}"
    product = 'container=~"service|mcp-server"'
    texts = MESSAGES.roadmap
    return (
        LiveCheck(
            name=texts.release_check_images,
            source=CheckSource.PROMETHEUS,
            query=(
                f"(sum(kube_pod_container_info{{{_NAMESPACE}, {product}, {pinned}}}) or vector(0))"
                f" / sum(kube_pod_container_info{{{_NAMESPACE}, {product}}})"
            ),
            judge=_exactly(1, texts.release_check_images_detail, scale=100),
        ),
        LiveCheck(
            name=texts.release_check_restarts,
            source=CheckSource.PROMETHEUS,
            query=(
                f"sum(kube_pod_container_status_restarts_total{{{_NAMESPACE}}}"
                f" * on (namespace, pod, container) group_left () {running})"
            ),
            judge=_at_most(0, texts.release_check_restarts_detail),
        ),
        LiveCheck(
            name=texts.release_check_scrape,
            source=CheckSource.PROMETHEUS,
            query='min(up{job="roadmap-service"})',
            judge=_exactly(1, texts.release_check_scrape_detail),
        ),
        LiveCheck(
            name=texts.release_check_metrics,
            source=CheckSource.PROMETHEUS,
            query=(
                f"count(last_over_time({CONST_SERVICE_METRIC_BUDGET_LIMIT}"
                f'{{job="roadmap-service"}}{settled})'
                " * on (namespace, pod, container) group_left ()"
                f" max by (namespace, pod, container) (last_over_time({running}{settled})))"
            ),
            judge=_at_least(1, texts.release_check_metrics_detail),
        ),
        LiveCheck(
            name=texts.release_check_sweeps,
            source=CheckSource.PROMETHEUS,
            query=(
                "max by (repo) (last_over_time("
                "devops_cli_roadmap_sweep_last_success_timestamp_seconds"
                f'{{job="roadmap-sweep"}}{window}))'
            ),
            judge=_swept(repos, release.live_at),
        ),
        LiveCheck(
            name=texts.release_check_alerts,
            source=CheckSource.PROMETHEUS,
            query=_new_alerts_query(minutes),
            judge=_no_new_alert,
        ),
        LiveCheck(
            name=texts.release_check_logs,
            source=CheckSource.LOKI,
            query=f'sum(count_over_time({{{_NAMESPACE}, container="service"}} {settled}))',
            judge=_at_least(1, texts.release_check_logs_detail),
        ),
        LiveCheck(
            name=texts.release_check_errors,
            source=CheckSource.LOKI,
            # Loki gives no series for zero lines. `vector(0)` makes that a count, and the check of
            # the log lines finds a Loki that holds no line at all.
            query=(
                f"sum(count_over_time({{{_NAMESPACE}}}"
                f' | detected_level=~"{_ERROR_LEVELS}" {window})) or vector(0)'
            ),
            judge=_error_lines(max_error_lines),
        ),
    )


def outcome_of(check: LiveCheck, series: Sequence[PrometheusSeries]) -> CheckOutcome:
    """The outcome of `check` for the answer `series`. No series, or a value that is no number,
    gives `no_data`."""
    if not series or any(_number(item) is None for item in series):
        return CheckOutcome(
            check.name, CheckResult.NO_DATA, MESSAGES.roadmap.release_check_no_series
        )
    result, detail = check.judge(series)
    return CheckOutcome(check.name, result, detail)


def verdict(outcomes: Sequence[CheckOutcome]) -> CheckResult:
    """The result of the release: `failed` when a check failed, else `no_data` when a check has no
    data or no check ran, else `passed`."""
    results = {outcome.result for outcome in outcomes}
    if CheckResult.FAILED in results:
        return CheckResult.FAILED
    return CheckResult.PASSED if results == {CheckResult.PASSED} else CheckResult.NO_DATA


def with_pass_line(body: str, release: LiveRelease) -> str | None:
    """`body` of a GitHub release with the line of a passed check at its end, or None when the body
    has the line. The line gives the end of the window, so each run writes the same text."""
    if CONST_ROADMAP_RELEASE_CHECK_MARKER in body:
        return None
    line = MESSAGES.roadmap.release_check_passed_line.format(
        marker=CONST_ROADMAP_RELEASE_CHECK_MARKER,
        minutes=CONST_ROADMAP_RELEASE_CHECK_WINDOW_MINUTES,
        time=release.window_end.strftime("%Y-%m-%d %H:%M UTC"),
    )
    text = body.rstrip()
    return f"{text}\n\n{line}\n" if text else f"{line}\n"


def issue_marker(release: LiveRelease) -> str:
    """The line of an issue body that names the release, so each release has one issue."""
    return CONST_ROADMAP_RELEASE_CHECK_MARKER.replace(" -->", f": {release.tag} -->")


def issue_title(release: LiveRelease, result: CheckResult) -> str:
    texts = MESSAGES.roadmap
    title = (
        texts.release_check_issue_title_failed
        if result is CheckResult.FAILED
        else texts.release_check_issue_title_no_data
    )
    return title.format(tag=release.tag)


def issue_body(release: LiveRelease, outcomes: Sequence[CheckOutcome]) -> str:
    """The body of the issue: the release, its window, and one row for each check."""
    rows = "\n".join(
        f"| {outcome.name} | {outcome.result.value.replace('_', ' ')} | {outcome.detail} |"
        for outcome in outcomes
    )
    return MESSAGES.roadmap.release_check_issue_body.format(
        tag=release.tag,
        live_at=release.live_at.strftime("%Y-%m-%d %H:%M UTC"),
        minutes=CONST_ROADMAP_RELEASE_CHECK_WINDOW_MINUTES,
        rows=rows,
        marker=issue_marker(release),
    )


def _new_alerts_query(minutes: int) -> str:
    """The alerts that fired in the window and did not fire when the release went live, by name.
    `Watchdog` always fires: its series shows that Prometheus evaluates the rules."""
    firing = 'ALERTS{alertstate="firing"'
    selectors = (f"{firing}, {_NAMESPACE}}}", f'{firing}, alertname=~"{_PRODUCT_ALERTS}"}}')
    new = " or ".join(
        f"(last_over_time({selector}[{minutes}m]) unless {selector} offset {minutes}m)"
        for selector in selectors
    )
    return f'count by (alertname) ({firing}, alertname="Watchdog"}} or {new})'


def _no_new_alert(series: Sequence[PrometheusSeries]) -> tuple[CheckResult, str]:
    names = {item.labels.get("alertname", "") for item in series}
    texts = MESSAGES.roadmap
    if "Watchdog" not in names:
        return CheckResult.NO_DATA, texts.release_check_no_watchdog
    if new := sorted(names - {"Watchdog"}):
        return CheckResult.FAILED, texts.release_check_alerts_detail.format(names=", ".join(new))
    return CheckResult.PASSED, texts.release_check_alerts_none


def _swept(
    repos: Sequence[str], live_at: datetime
) -> Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]:
    keys = {RepoRef(repo).key for repo in repos}

    def judge(series: Sequence[PrometheusSeries]) -> tuple[CheckResult, str]:
        last: Mapping[str, float] = {
            item.labels.get("repo", ""): _number(item) or 0.0 for item in series
        }
        done = sum(last.get(key, 0.0) >= live_at.timestamp() for key in keys)
        detail = MESSAGES.roadmap.release_check_sweeps_detail.format(done=done, total=len(keys))
        if not keys:
            return CheckResult.NO_DATA, detail
        return (CheckResult.PASSED if done == len(keys) else CheckResult.FAILED), detail

    return judge


def _error_lines(
    limit: int | None,
) -> Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]:
    """At most `limit` lines. With no limit, the check gives the count and judges nothing."""

    def judge(series: Sequence[PrometheusSeries]) -> tuple[CheckResult, str]:
        texts = MESSAGES.roadmap
        count = int(_number(series[0]) or 0)
        if limit is None:
            return CheckResult.NO_DATA, texts.release_check_errors_no_limit.format(count=count)
        detail = texts.release_check_errors_detail.format(count=count, limit=limit)
        return (CheckResult.PASSED if count <= limit else CheckResult.FAILED), detail

    return judge


def _exactly(
    wanted: float, detail: str, *, scale: float = 1
) -> Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]:
    return _compare(lambda value: value == wanted, detail, scale=scale)


def _at_least(
    wanted: float, detail: str
) -> Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]:
    return _compare(lambda value: value >= wanted, detail)


def _at_most(
    wanted: float, detail: str
) -> Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]:
    return _compare(lambda value: value <= wanted, detail)


def _compare(
    holds: Callable[[float], bool], detail: str, *, scale: float = 1
) -> Callable[[Sequence[PrometheusSeries]], tuple[CheckResult, str]]:
    """The rule of a query that gives one value."""

    def judge(series: Sequence[PrometheusSeries]) -> tuple[CheckResult, str]:
        value = _number(series[0]) or 0.0
        result = CheckResult.PASSED if holds(value) else CheckResult.FAILED
        return result, detail.format(value=f"{value * scale:g}")

    return judge


def _number(item: PrometheusSeries) -> float | None:
    """The value of `item`, or None for a value that is no number."""
    try:
        value = float(item.value)
    except ValueError:
        return None
    return None if math.isnan(value) else value


__all__ = [
    "WINDOW",
    "CheckOutcome",
    "CheckResult",
    "CheckSource",
    "LiveCheck",
    "LiveRelease",
    "due_release",
    "issue_body",
    "issue_marker",
    "issue_title",
    "live_checks",
    "outcome_of",
    "verdict",
    "with_pass_line",
]
