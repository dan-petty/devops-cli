"""SRE incident trigger detection and issue deduplication job (#5477, docs/guidelines/sre.md)."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import cache, partial
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import httpx2

from devops_cli.config.constants import (
    CONST_GIT_MAIN_BRANCH,
    CONST_MASKED_HOST,
    CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS,
    CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES,
    CONST_ROADMAP_INCIDENT_FAILED_LOGS,
    CONST_ROADMAP_INCIDENT_LOG_LINE_CHARS,
    CONST_ROADMAP_INCIDENT_LOG_TIMEOUT_SECONDS,
    CONST_ROADMAP_INCIDENT_PROMETHEUS_TIMEOUT_SECONDS,
    CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES,
)
from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE, DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.http import ServiceRequestError
from devops_cli.github.check_verdict import (
    CheckBucket,
    PRCheckItem,
    read_check_runs,
    read_required_check_names,
)
from devops_cli.github.repo_ref import is_repository_name
from devops_cli.github.run_view import fetch_job_log
from devops_cli.github.session import get_github_session
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.http.retry import service_error
from devops_cli.models.prometheus import PrometheusQueryResult
from devops_cli.output import Text
from devops_cli.prometheus.client import PrometheusClient, PrometheusContentTypeError
from devops_cli.prometheus.slo_render import DEFAULT_SLO_SPECS_DIR
from devops_cli.prometheus.slo_specs import (
    SLO_WINDOW_DAYS,
    SloSpec,
    event_count_query,
    load_slo_specs,
)
from devops_cli.roadmap.close_after import close_after_time
from devops_cli.roadmap.fence import code_fence
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.job_comments import post_client_job_comment
from devops_cli.roadmap.stores.visibility import Visibility, visibility_of
from devops_cli.security.sanitizer import mask_private_hosts, mask_secrets

if TYPE_CHECKING:
    from devops_cli.config.settings import (
        RoadmapIncidentConfig,
        RoadmapIncidentJobTriggersConfig,
    )
    from devops_cli.github.client import GitHubClient, IssueSearchHit
    from devops_cli.github.session import GitHubSession

logger = logging.getLogger(__name__)

INCIDENT_SEARCH_MARKER: Final[str] = "devops-incident-class"
# The start of the body of an incident issue, before the class of its signal.
INCIDENT_BODY_HEADING: Final[str] = "### Incident Trigger ("
ALLOWED_ALERT_LABELS: Final[frozenset[str]] = frozenset(
    {
        "alertname",
        "severity",
        "namespace",
        "service",
        "slo",
        "node",
        "job",
        "job_name",
        "persistentvolumeclaim",
        "resource",
        # `mountpoint` stays out: `sanitize_public_text` keeps device paths (#11171).
        "component",
        "env",
        "tier",
        "ci_workflow",
        "ci_job",
        "ci_branch",
        "row",
        "sloth_service",
        "sloth_slo",
        "sloth_severity",
    }
)
CI_JOB_TIME_ALERT_NAME: Final[str] = "CIJobTimeOverBudget"
# The classes of the alerts of the cluster, whose issues `roadmap.incident.issue_repo` moves
# (#11281). `ci_job_time` is not one: the stage job reads the CI run times of the repository that
# holds the issue.
_CLUSTER_ALERT_CLASSES: Final[frozenset[str]] = frozenset(
    {"critical_alert", "slo_burn", "warning_alert"}
)
WATCHDOG_ALERT_NAME: Final[str] = "Watchdog"
_SLOTH_PAGE_SEVERITY: Final[str] = "page"
# The error query of a Sloth page alert must count this many over `burn_rate_hours`, so one failed
# event of a counter SLI opens no incident (the owner decision on #10320).
_SLOTH_MIN_FAILED_EVENTS: Final[int] = 2
_ALERTMANAGER_SERVICE: Final[str] = "Alertmanager"
_ALERTMANAGER_URL_SETTING: Final[str] = "roadmap.incident.alertmanager_url"
_INCIDENT_LABELS: Final[tuple[str, ...]] = (
    "type/bug",
    "scope/monitoring",
    "status/new",
    "priority/p0-critical",
)
_WARNING_TICKET_LABELS: Final[tuple[str, ...]] = (
    "type/bug",
    "scope/monitoring",
    "status/new",
    "priority/p2-medium",
)
_CI_INCIDENT_LABELS: Final[tuple[str, ...]] = (
    "type/bug",
    "scope/ci",
    "status/new",
    "priority/p0-critical",
)
_SECURITY_VALUE_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:cve-\d+|exploit|vulnerability|secret|token|password|credential|private[_ ]key|bearer)\b",
    re.IGNORECASE,
)
_REVERT_COMMIT_RE: Final[re.Pattern[str]] = re.compile(r"^revert\b", re.IGNORECASE)


@dataclass(frozen=True)
class Alarm:
    """The alarm issue of an incident class: its repository and number, and whether this run filed
    it or commented on it."""

    repo: str
    number: int
    filed: bool
    commented: bool = False
    body: str = ""


@dataclass(frozen=True)
class EarlierIssues:
    """The alert issues of `repo`, the repository that got them before
    `roadmap.incident.issue_repo` named another one (#11281)."""

    repo: str
    hits: Sequence[IssueSearchHit]


def _open_alarm(hits: Sequence[IssueSearchHit], marker: str) -> IssueSearchHit | None:
    """The oldest open issue of `hits` whose body holds `marker`, or None."""
    return min(
        (hit for hit in hits if hit.state == "open" and marker in (hit.body or "")),
        key=attrgetter("number"),
        default=None,
    )


def _any_alarm(hits: Sequence[IssueSearchHit], marker: str) -> IssueSearchHit | None:
    """The oldest issue of `hits` of any state whose body holds `marker`, or None."""
    return min(
        (hit for hit in hits if marker in (hit.body or "")),
        key=attrgetter("number"),
        default=None,
    )


def raise_incident_alarm(
    client: GitHubClient,
    repo: str,
    *,
    search_marker: str,
    marker: str,
    title: str,
    body: Callable[[], str],
    repeat_comment: str,
    labels: Sequence[str],
    facts: Mapping[str, Any] | None = None,
    assignees: Sequence[str] = (),
    post_repeat_comment: bool = True,
    earlier: EarlierIssues | None = None,
    file_once: bool = False,
) -> Alarm:
    """Keep one open issue for each alarm class marker; comment on the open issue on a repeat
    (#5477). The repeat comment is an EVENT whose hash comes from `facts`, so a run that finds the
    same facts adds no second comment while the alarm stays active (#6193). Warning tickets set
    `post_repeat_comment=False` so an open ticket gets no repeat comment (#8872). The alarm calls
    `body` only for a new issue (#11588). A class with `file_once=True` files an issue only once:
    an issue of the class of any state stops a new issue, and the alarm returns it unchanged
    (#11765).

    A new issue gets each login of `assignees` that GitHub can assign in `repo` (#9469). An open
    issue with no assignee gets them too, before the repeat comment and also when the comment is
    a repeat that the store does not write, so GitHub sends an "assigned" notification for an
    issue that opened before the setting or without the login (#9613). An open issue that has an
    assignee keeps its assignees. GitHub refuses a new issue when it cannot assign a login, so
    the job checks each login first and logs a warning for a login that GitHub cannot assign.

    An open issue of the class in `earlier` stays the issue of the class when `repo` holds none,
    so a class gets no second issue after `roadmap.incident.issue_repo` changes (#11281)."""
    hits = client.search_issue_bodies(repo, search_marker)
    held = _open_alarm(hits, marker)
    if held is None and earlier is not None:
        held = _open_alarm(earlier.hits, marker)
        repo = repo if held is None else earlier.repo
    if held is None and file_once:
        seen = _any_alarm(hits, marker)
        if seen is not None:
            return Alarm(
                repo=repo, number=seen.number, filed=False, commented=False, body=seen.body or ""
            )
    if held is not None:
        if assignees and not held.assignees:
            effect = f"the open incident issue #{held.number} stays without this assignee."
            if assignable := _assignable_logins(client, repo, assignees, effect=effect):
                client.add_assignees(repo, held.number, assignable)
        if post_repeat_comment:
            post_client_job_comment(
                repo,
                held.number,
                JobComment(
                    job=CommentJob.INCIDENT,
                    key=marker,
                    kind=CommentKind.EVENT,
                    body=repeat_comment,
                    facts=facts or {},
                ),
                client=client,
            )
        return Alarm(
            repo=repo,
            number=held.number,
            filed=False,
            commented=post_repeat_comment,
            body=held.body or "",
        )
    assignable = _assignable_logins(
        client, repo, assignees, effect="the new incident issue opens without this assignee."
    )
    text = body()
    number = client.create_issue(repo, title=title, body=text, labels=labels, assignees=assignable)
    return Alarm(repo=repo, number=number, filed=True, body=text)


def _assignable_logins(
    client: GitHubClient, repo: str, logins: Sequence[str], *, effect: str
) -> list[str]:
    """The logins of `logins` that GitHub can assign in `repo` ("Check if a user can be
    assigned"). Each other login logs one warning that names it, `repo` and `effect`."""
    assignable: list[str] = []
    for login in logins:
        if client.can_be_assigned(repo, login):
            assignable.append(login)
        else:
            logger.warning("GitHub cannot assign %s in %s: %s", login, repo, effect)
    return assignable


@dataclass(frozen=True)
class IncidentSignal:
    """One incident trigger crossing ready for reporting or dry-run planning.

    `episode` is the key of one occurrence of the class: the Alertmanager `startsAt` of an alert,
    or the head commit of `main` for a red required check (#9613). It is empty for a class that
    has no start of its own, such as an SLO budget, so that class writes one event comment for
    each open issue. `episode_text` is the sentence of the event comment that names the episode.
    `evidence` reads what only the body of a new issue holds after `details`, so a signal of an open
    issue costs no such read (#11588).
    """

    incident_class: str
    class_key: str
    title: str
    summary: str
    details: str
    occurred_at: str
    labels: tuple[str, ...] = _INCIDENT_LABELS
    episode: str = ""
    episode_text: str = ""
    assign_commander: bool = True
    post_repeat_comment: bool = True
    file_once: bool = False
    object_labels: tuple[tuple[str, str], ...] = ()
    evidence: Callable[[], str] | None = field(default=None, compare=False)


# An issue as GitHub names it in the text of the repository of the run: the number of an issue of
# that repository, and `owner/name#<number>` for an issue of another one.
IssueName = int | str


def _issue_name(repo: str, number: int, *, seen_from: str) -> IssueName:
    """The name of issue `number` of `repo` in the text of the repository `seen_from`."""
    return number if repo == seen_from else f"{repo}#{number}"


@dataclass(frozen=True)
class IncidentRunResult:
    """Outcome of running the incident evaluation pass."""

    mode: str
    planned_signals: tuple[IncidentSignal, ...] = ()
    opened: list[IssueName] | None = None
    commented: list[IssueName] | None = None
    closed: list[IssueName] | None = None

    def __post_init__(self) -> None:
        if self.closed is None:
            object.__setattr__(self, "closed", [])
        if self.opened is None:
            object.__setattr__(self, "opened", [])
        if self.commented is None:
            object.__setattr__(self, "commented", [])


def sanitize_public_text(text: str) -> str:
    """Apply secret redaction and private host/IP masking before publishing issue text."""
    if not text:
        return ""
    return mask_private_hosts(mask_secrets(text))


def _is_security_class_value(value: str) -> bool:
    """Report whether `value` appears to carry security-sensitive information or masked secrets."""
    return bool(_SECURITY_VALUE_RE.search(value)) or mask_secrets(value) != value


def allowlisted_alert_labels(labels: Mapping[str, Any]) -> dict[str, str]:
    """Filter alert labels to `ALLOWED_ALERT_LABELS`, dropping security-class values and masking hosts."""
    safe: dict[str, str] = {}
    for key in sorted(labels):
        if key not in ALLOWED_ALERT_LABELS:
            continue
        raw = str(labels[key]).strip()
        if not raw or _is_security_class_value(raw):
            continue
        safe[key] = sanitize_public_text(raw)
    return safe


def _parse_iso_datetime(raw: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string to UTC `datetime`, or None when invalid."""
    if not raw:
        return None
    normalized = raw.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _matcher_matches(matcher: Mapping[str, Any], labels: Mapping[str, Any]) -> bool:
    """Evaluate a single Alertmanager silence matcher against alert `labels`."""
    name = str(matcher.get("name", ""))
    expected = str(matcher.get("value", ""))
    actual = str(labels.get(name, ""))
    is_regex = bool(matcher.get("isRegex", False))
    is_equal = bool(matcher.get("isEqual", True))
    if is_regex:
        matched = bool(re.fullmatch(expected, actual))
    else:
        matched = actual == expected
    return matched if is_equal else not matched


def _silence_matches_alert(
    silence: Mapping[str, Any],
    labels: Mapping[str, Any],
    *,
    at: datetime | None = None,
    allow_expired: bool = False,
) -> bool:
    """Report whether an Alertmanager silence matches `labels` (and covers `at` when given).

    When `allow_expired` is False (live incident checks), only `active` silences match.
    When `allow_expired` is True (historical project review windows, #7350), `active` and
    `expired` silences match when their `[startsAt, endsAt]` span covers `at`.
    """
    status = silence.get("status")
    if isinstance(status, Mapping):
        state = str(status.get("state", "active"))
        allowed = ("active", "expired") if allow_expired else ("active",)
        if state not in allowed:
            return False
    if at is not None:
        starts = _parse_iso_datetime(str(silence.get("startsAt") or ""))
        ends = _parse_iso_datetime(str(silence.get("endsAt") or ""))
        if starts is None or ends is None or not (starts <= at <= ends):
            return False
    matchers = silence.get("matchers")
    if not isinstance(matchers, Sequence) or not matchers:
        return False
    return all(_matcher_matches(m, labels) for m in matchers if isinstance(m, Mapping))


def silence_time_span(silence: Mapping[str, Any]) -> tuple[datetime, datetime] | None:
    """Return `(startsAt, endsAt)` in UTC for an Alertmanager silence, or None if invalid (#7350)."""
    starts = _parse_iso_datetime(str(silence.get("startsAt") or ""))
    ends = _parse_iso_datetime(str(silence.get("endsAt") or ""))
    if starts is None or ends is None or ends <= starts:
        return None
    return starts, ends


def is_alert_silenced(alert: Mapping[str, Any], silences: Sequence[Mapping[str, Any]]) -> bool:
    """Return True if Alertmanager marks the alert silenced or an active silence matches it."""
    status = alert.get("status")
    if isinstance(status, Mapping):
        if status.get("silencedBy") or status.get("inhibitedBy"):
            return True
    labels = alert.get("labels")
    if not isinstance(labels, Mapping):
        return False
    return any(_silence_matches_alert(s, labels) for s in silences)


def _read_alertmanager_json(
    client: httpx2.Client, url: str, *, params: Mapping[str, str] | None = None
) -> Any:
    """GET `url` and return the JSON body. A network error, a failed status or a body that is not
    JSON raises `ServiceRequestError`, a `DevOpsCLIError`, so a caller that degrades on
    `DevOpsCLIError` sees no raw `httpx2` or `json` error (#10054)."""
    try:
        response = client.get(url, params=params)
        response.raise_for_status()
    except httpx2.HTTPError as exc:
        raise service_error(_ALERTMANAGER_SERVICE, exc, setting=_ALERTMANAGER_URL_SETTING) from exc
    try:
        return response.json()
    except ValueError as exc:
        raise _reply_error(response.status_code, "the reply is not JSON") from exc


def _reply_error(status_code: int | None, problem: str) -> ServiceRequestError:
    """The error of an answer of Alertmanager that says nothing about its alerts."""
    return ServiceRequestError(
        f"{_ALERTMANAGER_SERVICE}: {problem}. Check {_ALERTMANAGER_URL_SETTING} and the alert "
        "delivery.",
        service=_ALERTMANAGER_SERVICE,
        status_code=status_code,
        attempts=1,
        seconds=0.0,
    )


def fetch_alertmanager_silences(
    base_url: str, *, timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS
) -> list[dict[str, Any]]:
    """Read Alertmanager silences (`GET /api/v2/silences`) in all states (#7350). A refused
    connection or a failed status raises `ServiceRequestError` (#10054)."""
    clean_base = base_url.rstrip("/")
    with http_client(level=EgressLevel.PRIVATE, timeout=timeout) as client:
        raw_silences = _read_alertmanager_json(client, f"{clean_base}/api/v2/silences")
    return (
        [item for item in raw_silences if isinstance(item, dict)]
        if isinstance(raw_silences, list)
        else []
    )


def fetch_alertmanager_alerts(
    base_url: str,
    *,
    params: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """Read the alerts of Alertmanager (`GET /api/v2/alerts`). With no `params`, Alertmanager lists
    each active alert, the silenced and the inhibited ones too. A refused connection or a failed
    status raises `ServiceRequestError` (#10054)."""
    clean_base = base_url.rstrip("/")
    with http_client(level=EgressLevel.PRIVATE, timeout=timeout) as client:
        raw_alerts = _read_alertmanager_json(client, f"{clean_base}/api/v2/alerts", params=params)
    return (
        [item for item in raw_alerts if isinstance(item, dict)]
        if isinstance(raw_alerts, list)
        else []
    )


def require_watchdog(alerts: Sequence[Mapping[str, Any]]) -> None:
    """Raise `ServiceRequestError` when `alerts` holds no `Watchdog`. That alert fires at all
    times, so a list without it shows a broken alert path and not a quiet alert (#10319)."""
    if not any(
        (alert.get("labels") or {}).get("alertname") == WATCHDOG_ALERT_NAME for alert in alerts
    ):
        raise _reply_error(
            200, f"the list of alerts holds no {WATCHDOG_ALERT_NAME}, so no alert reads as quiet"
        )


def fetch_alertmanager_state(
    base_url: str, *, timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read active alerts and silences from Alertmanager HTTP API v2. A refused connection or a
    failed status raises `ServiceRequestError` (#10054)."""
    alerts = fetch_alertmanager_alerts(
        base_url,
        params={"active": "true", "silenced": "false", "inhibited": "false"},
        timeout=timeout,
    )
    silences = fetch_alertmanager_silences(base_url, timeout=timeout)
    return alerts, silences


def _parse_float(value: Any) -> float | None:
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def _alert_duration_minutes(alert: Mapping[str, Any], now: datetime) -> float:
    started = _parse_iso_datetime(str(alert.get("startsAt") or ""))
    if started is None:
        return 0.0
    return max(0.0, (now - started).total_seconds() / 60.0)


def _alert_episode(alert: Mapping[str, Any]) -> tuple[str, str]:
    """The episode and the episode text of a signal of `alert`: its `startsAt`, which
    Alertmanager keeps while the alert fires and sets again when the alert fires after its end.
    An alert with no `startsAt` has no episode."""
    started = str(alert.get("startsAt") or "")
    return (started, f"The alert started at {started}.") if started else ("", "")


def _ci_job_time_signal(
    alert: Mapping[str, Any],
    safe_labels: Mapping[str, str],
    occurred: str,
) -> IncidentSignal:
    """Build the single CI job-time `IncidentSignal` for a `CIJobTimeOverBudget` alert (#7513)."""
    episode, episode_text = _alert_episode(alert)
    ci_workflow = safe_labels.get("ci_workflow") or "unknown"
    ci_job = safe_labels.get("ci_job") or "unknown"
    ci_branch = safe_labels.get("ci_branch") or "unknown"
    raw_annotations = alert.get("annotations")
    annotations: Mapping[str, Any] = raw_annotations if isinstance(raw_annotations, Mapping) else {}
    mean_seconds = sanitize_public_text(str(annotations.get("mean_seconds") or "").strip())
    limit_seconds = sanitize_public_text(str(annotations.get("limit_seconds") or "").strip())
    timing = (
        f" (mean_seconds={mean_seconds}, limit_seconds={limit_seconds})"
        if mean_seconds or limit_seconds
        else ""
    )
    return IncidentSignal(
        incident_class="ci_job_time",
        class_key=f"ci-job-time:{ci_workflow}:{ci_job}:{ci_branch}",
        title=sanitize_public_text(f"fix(ci): job {ci_job} exceeds duration budget"),
        summary=sanitize_public_text(
            f"CI job `{ci_job}` in workflow `{ci_workflow}` on `{ci_branch}` exceeded its "
            f"duration budget{timing}."
        ),
        details=f"Labels: {dict(safe_labels)}",
        occurred_at=occurred,
        labels=_CI_INCIDENT_LABELS,
        episode=episode,
        episode_text=episode_text,
    )


# The labels that the class key of a warning ticket holds or that every warning alert has. The
# other allowlisted labels name the object of the alert (#10359).
_WARNING_CLASS_LABELS: Final[frozenset[str]] = frozenset(
    {"alertname", "severity", "namespace", "node"}
)


def _object_text(labels: Sequence[tuple[str, str]]) -> str:
    """The object of a warning alert as text: `key=value` pairs, in key order."""
    return ", ".join(f"{key}={value}" for key, value in labels)


def _warning_alert_signal(
    alert: Mapping[str, Any],
    safe_labels: Mapping[str, str],
    active_minutes: float,
    triggers: RoadmapIncidentJobTriggersConfig,
    occurred: str,
) -> IncidentSignal:
    """Build the P2 ticket `IncidentSignal` for an unsilenced warning alert (#8872)."""
    alertname = safe_labels.get("alertname") or "Alert"
    key_parts = [f"warning:{alertname}"]
    if namespace := safe_labels.get("namespace"):
        key_parts.append(f"ns={namespace}")
    if node := safe_labels.get("node"):
        key_parts.append(f"node={node}")
    raw_annotations = alert.get("annotations")
    annotations: Mapping[str, Any] = raw_annotations if isinstance(raw_annotations, Mapping) else {}
    ann_summary = sanitize_public_text(str(annotations.get("summary") or "").strip())
    ann_description = sanitize_public_text(str(annotations.get("description") or "").strip())
    ann_runbook = sanitize_public_text(str(annotations.get("runbook_url") or "").strip())
    base_summary = (
        f"Warning alert `{alertname}` active for {active_minutes:.0f} min "
        f"(>= {triggers.warning_alert_minutes:g} min)."
    )
    summary = sanitize_public_text(f"{base_summary} {ann_summary}" if ann_summary else base_summary)
    detail_lines: list[str] = []
    if ann_description:
        detail_lines.append(f"Description: {ann_description}")
    if ann_runbook:
        detail_lines.append(f"Runbook: {ann_runbook}")
    detail_lines.append(f"Labels: {dict(safe_labels)}")
    episode, episode_text = _alert_episode(alert)
    object_labels = tuple(
        sorted(
            (key, value) for key, value in safe_labels.items() if key not in _WARNING_CLASS_LABELS
        )
    )
    return IncidentSignal(
        incident_class="warning_alert",
        class_key=":".join(key_parts),
        # `fix`, not `task` (#10727): the ticket of a warning alert may end in a change to a
        # rule, a manifest or code, and a task item gets no refine, stage or implement run.
        title=sanitize_public_text(f"fix(monitoring): warning alert {alertname}"),
        summary=summary,
        details="\n\n".join(detail_lines),
        occurred_at=occurred,
        labels=_WARNING_TICKET_LABELS,
        episode=episode,
        episode_text=episode_text,
        assign_commander=False,
        post_repeat_comment=False,
        object_labels=object_labels,
    )


def _evaluate_single_alert(
    alert: Mapping[str, Any],
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
) -> IncidentSignal | None:
    labels = alert.get("labels")
    if not isinstance(labels, Mapping):
        return None
    safe_labels = allowlisted_alert_labels(labels)
    alertname = safe_labels.get("alertname") or "Alert"
    severity = str(labels.get("severity", "")).lower()
    active_minutes = _alert_duration_minutes(alert, now)
    occurred = str(alert.get("startsAt") or now.isoformat())

    if alertname == CI_JOB_TIME_ALERT_NAME:
        return _ci_job_time_signal(alert, safe_labels, occurred)

    episode, episode_text = _alert_episode(alert)

    burn_rate = _parse_float(labels.get("burn_rate"))
    events = _parse_float(labels.get("events"))
    slo = safe_labels.get("slo") or str(labels.get("slo") or "")
    if (
        burn_rate is not None
        and slo
        and (events is None or events >= triggers.min_events)
        and burn_rate >= triggers.burn_rate
        and active_minutes >= triggers.burn_rate_hours * 60.0
    ):
        return IncidentSignal(
            incident_class="slo_burn",
            class_key=f"slo-burn:{slo}",
            title=sanitize_public_text(f"fix(monitoring): incident on SLO {slo}, trigger 1"),
            summary=sanitize_public_text(
                f"SLO `{slo}` burn rate {burn_rate:g}x >= {triggers.burn_rate:g}x trigger "
                f"for {active_minutes:.0f} min."
            ),
            details=f"Labels: {safe_labels}",
            occurred_at=occurred,
            episode=episode,
            episode_text=episode_text,
        )

    is_node_not_ready = alertname == "NodeNotReady"
    if (
        severity == "critical" or is_node_not_ready
    ) and active_minutes >= triggers.critical_alert_minutes:
        return IncidentSignal(
            incident_class="critical_alert",
            class_key=f"alert:{alertname}:{safe_labels.get('node') or safe_labels.get('service') or 'cluster'}",
            title=sanitize_public_text(f"fix(k8s): incident on alert {alertname}"),
            summary=sanitize_public_text(
                f"Alert `{alertname}` active for {active_minutes:.0f} min "
                f"(>= {triggers.critical_alert_minutes:g} min)."
            ),
            details=f"Labels: {safe_labels}",
            occurred_at=occurred,
            episode=episode,
            episode_text=episode_text,
        )
    if (
        severity == "warning"
        and alertname != WATCHDOG_ALERT_NAME
        and active_minutes >= triggers.warning_alert_minutes
    ):
        return _warning_alert_signal(alert, safe_labels, active_minutes, triggers, occurred)
    return None


def evaluate_alertmanager_triggers(
    alerts: Sequence[Mapping[str, Any]],
    silences: Sequence[Mapping[str, Any]],
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
) -> list[IncidentSignal]:
    """Build incident signals for active, unsilenced Alertmanager alerts crossing configured bars."""
    signals: list[IncidentSignal] = []
    for alert in alerts:
        if is_alert_silenced(alert, silences):
            continue
        signal = _evaluate_single_alert(alert, triggers, now=now)
        if signal is not None:
            signals.append(signal)
    return signals


def _sloth_page_alerts(
    alerts: Sequence[Mapping[str, Any]],
    silences: Sequence[Mapping[str, Any]],
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
) -> list[Mapping[str, Any]]:
    """The unsilenced Sloth `page` alerts that fired for `burn_rate_hours` or more."""
    return [
        alert
        for alert in alerts
        if isinstance(labels := alert.get("labels"), Mapping)
        and labels.get("sloth_severity") == _SLOTH_PAGE_SEVERITY
        and _alert_duration_minutes(alert, now) >= triggers.burn_rate_hours * 60.0
        and not is_alert_silenced(alert, silences)
    ]


class _EventReads:
    """The Prometheus reads of one run. Each query is sent one time, and a failed query raises the
    same error for each alert that asks it, so a failed SLO costs one bounded read."""

    def __init__(self, prometheus_url: str | None) -> None:
        self._url = prometheus_url
        self._held: dict[str, PrometheusQueryResult | DevOpsCLIError] = {}

    def count(self, spec: SloSpec, template: str, window: str, labels: Mapping[str, Any]) -> float:
        """The events that the query `template` of `spec` counts over `window` for the series with
        the labels of `labels` that the total query of the spec groups by."""
        query = event_count_query(template, window)
        if query not in self._held:
            try:
                self._held[query] = self._read(query)
            except DevOpsCLIError as exc:
                self._held[query] = exc
        held = self._held[query]
        if isinstance(held, DevOpsCLIError):
            raise held
        return sum(
            _parse_float(series.value) or 0.0
            for series in held.series
            if all(series.labels.get(key) == labels.get(key) for key in spec.grouping)
        )

    def _read(self, query: str) -> PrometheusQueryResult:
        if not self._url:
            raise ConfigurationError(
                "Set prometheus.url: a Sloth page alert needs the event count of its SLO."
            )
        try:
            with PrometheusClient(
                self._url,
                EgressLevel.PRIVATE,
                timeout=CONST_ROADMAP_INCIDENT_PROMETHEUS_TIMEOUT_SECONDS,
            ) as client:
                return PrometheusQueryResult.from_instant_response(client.query(query))
        except PrometheusContentTypeError as exc:
            raise ConfigurationError(f"prometheus.url: {exc}") from exc


def _is_public_repository(session: GitHubSession, repo: str) -> bool:
    """Whether GitHub says that `repo` is public. A value that is no `owner/name`, such as the
    `other` of a metric label, a failed read, and an answer that does not say, count as not
    public."""
    if not is_repository_name(repo):
        return False

    def _is_private() -> bool:
        return bool((session.rest("GET", f"/repos/{repo}") or {}).get("private", True))

    return visibility_of(repo, _is_private) is Visibility.PUBLIC


def _sloth_page_signal(
    alert: Mapping[str, Any],
    spec: SloSpec,
    reads: _EventReads,
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
    is_public: Callable[[str], bool] | None,
) -> IncidentSignal | None:
    """The trigger 1 signal of `alert`, or None when its series holds fewer than `min_events`
    events in the SLO window, or its error query counts fewer than `_SLOTH_MIN_FAILED_EVENTS` over
    `burn_rate_hours`. For `runner-jobs/duration` the count holds only the slow Jobs that ended in
    the window (#10339). `is_public` is None for a run that writes nothing: the signal then names no
    repository."""
    labels: Mapping[str, Any] = alert["labels"]
    slo = f"{spec.service}/{spec.name}"
    events = reads.count(spec, spec.total_query, f"{SLO_WINDOW_DAYS}d", labels)
    if events < triggers.min_events:
        logger.info(
            "No incident for the page alert of SLO %s: %.0f events in %d days, under %d",
            slo,
            events,
            SLO_WINDOW_DAYS,
            triggers.min_events,
        )
        return None
    window = f"{round(triggers.burn_rate_hours * 3600)}s"
    # The query counts real samples (#11126), so `round` only makes the float a whole number.
    failed = round(reads.count(spec, spec.error_query, window, labels))
    if failed < _SLOTH_MIN_FAILED_EVENTS:
        logger.info(
            "No incident for the page alert of SLO %s: %d failed events in %s, under %d",
            slo,
            failed,
            window,
            _SLOTH_MIN_FAILED_EVENTS,
        )
        return None
    source = ""
    repo = str(labels.get("repo") or "")
    if repo and is_public is not None:
        named = f"repository `{repo}`" if is_public(repo) else "a repository that is not public"
        source = f" of {named}"
    episode, episode_text = _alert_episode(alert)
    if episode and source:
        episode_text = f"The alert{source} started at {episode}."
    return IncidentSignal(
        incident_class="slo_burn",
        class_key=f"slo-burn:{slo}",
        title=sanitize_public_text(f"fix(monitoring): incident on SLO {slo}, trigger 1"),
        summary=sanitize_public_text(
            f"SLO `{slo}` page alert{source} active for "
            f"{_alert_duration_minutes(alert, now):.0f} min, with {events:.0f} events in its "
            f"{SLO_WINDOW_DAYS}-day window (>= {triggers.min_events})."
        ),
        details=f"Labels: {allowlisted_alert_labels(labels)}",
        occurred_at=str(alert.get("startsAt") or now.isoformat()),
        episode=episode,
        episode_text=sanitize_public_text(episode_text),
    )


def evaluate_sloth_page_triggers(
    alerts: Sequence[Mapping[str, Any]],
    silences: Sequence[Mapping[str, Any]],
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
    prometheus_url: str | None,
    slo_dir: Path,
    is_public: Callable[[str], bool] | None = None,
) -> tuple[list[IncidentSignal], DevOpsCLIError | None]:
    """Trigger 1 of the Sloth `page` alerts, with the low-sample guard of the SRE guideline
    (#10320). A Sloth alert has no guard of its own, so the job counts the events of each alert
    with the queries of its spec. Each alert is judged on its own. The second value is the error of
    an alert that could not be judged: the caller reports the other signals and then raises it."""
    pages = _sloth_page_alerts(alerts, silences, triggers, now=now)
    signals: list[IncidentSignal] = []
    failure: DevOpsCLIError | None = None
    if not pages:
        return signals, failure
    try:
        specs = {spec.sloth_id: spec for spec in load_slo_specs(slo_dir)}
    except DevOpsCLIError as exc:
        return signals, exc
    reads = _EventReads(prometheus_url)
    for alert in pages:
        sloth_id = str(alert["labels"].get("sloth_id") or "")
        try:
            if (spec := specs.get(sloth_id)) is None:
                raise ConfigurationError(
                    f"{slo_dir} holds no Sloth spec of the page alert with sloth_id `{sloth_id}`."
                )
            signal = _sloth_page_signal(alert, spec, reads, triggers, now=now, is_public=is_public)
        except DevOpsCLIError as exc:
            failure = exc
            continue
        if signal is not None:
            signals.append(signal)
    return signals, failure


def evaluate_slo_budget_triggers(
    budget_states: Sequence[Mapping[str, Any]],
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
) -> list[IncidentSignal]:
    """Emit Trigger 2 signals when >= `budget_used_percent` (50%) of an SLO's 28-day budget is spent."""
    signals: list[IncidentSignal] = []
    for entry in budget_states:
        slo = sanitize_public_text(str(entry.get("slo") or "").strip())
        used = _parse_float(entry.get("budget_used_percent"))
        events = _parse_float(entry.get("events"))
        if not slo or used is None:
            continue
        if events is not None and events < triggers.min_events:
            continue
        if used >= triggers.budget_used_percent:
            signals.append(
                IncidentSignal(
                    incident_class="slo_budget",
                    class_key=f"slo-budget:{slo}",
                    title=sanitize_public_text(
                        f"fix(monitoring): incident on SLO {slo}, trigger 2"
                    ),
                    summary=sanitize_public_text(
                        f"SLO `{slo}` spent {used:.1f}% of its 28-day budget "
                        f"(>= {triggers.budget_used_percent:g}% trigger)."
                    ),
                    details=f"SLO `{slo}` budget used: {used:.1f}%",
                    occurred_at=now.isoformat(),
                )
            )
    return signals


# A line that names an error or a failure: the evidence that a plan of the incident plans from
# (#11588). The word can end a longer one, such as `ModuleNotFoundError`, but starts none, such as
# `fail-on-cache-miss`.
_ERROR_LOG_LINE_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:errors?|err!|fail(?:ed|ures?|s)?|fatal|exception|traceback|panic)(?![\w-])", re.IGNORECASE
)
# The time that GitHub writes before each line of the log of a job.
_LOG_TIME_RE: Final[re.Pattern[str]] = re.compile(r"^\ufeff?(?:\d{4}-\d\d-\d\dT[\d:.]+Z )?")
# What GitHub Actions writes when a step starts and when it fails, and the style of the script of a
# step, which it prints before the output.
_STEP_START: Final[str] = "##[group]Run "
_STEP_ERROR: Final[str] = "##[error]"
_SCRIPT_LINE_STYLE: Final[str] = "\x1b[36;1m"
# The job in the link of a check that GitHub Actions ran.
_ACTIONS_JOB_RE: Final[re.Pattern[str]] = re.compile(r"/actions/runs/\d+/job/(\d+)")


def _error_log_lines(log: str) -> list[str]:
    """The last `CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES` error lines of the failed steps in `log`,
    each sanitized and cut to `CONST_ROADMAP_INCIDENT_LOG_LINE_CHARS`. A step stops at its error, so
    the lines at the end name the cause. The last two lines of a step count as error lines: what
    GitHub writes for the failure, and the last output, which can name the cause in other words."""
    found: list[str] = []
    in_failed_step = False
    last_lines = 0
    for line in reversed(log.splitlines()):
        raw = _LOG_TIME_RE.sub("", line)
        if raw.startswith(_STEP_START):
            in_failed_step = False
        elif raw.startswith(_STEP_ERROR) and not in_failed_step:
            in_failed_step, last_lines = True, 2
        if not in_failed_step or raw.startswith(_SCRIPT_LINE_STYLE):
            continue
        text = Text.from_ansi(raw).plain.strip()
        if text and (last_lines > 0 or _ERROR_LOG_LINE_RE.search(text)):
            found.append(sanitize_public_text(text)[:CONST_ROADMAP_INCIDENT_LOG_LINE_CHARS])
        last_lines -= bool(text)
        if len(found) == CONST_ROADMAP_INCIDENT_FAILED_LOG_LINES:
            break
    return found[::-1]


def _failed_step_text(session: GitHubSession, repo: str, job_id: str) -> str:
    """The failed steps of the Actions job `job_id`, as GitHub names them. The log is no source of
    the name: `gh` prints `UNKNOWN STEP` for some jobs."""
    try:
        job = session.rest("GET", f"/repos/{repo}/actions/jobs/{job_id}")
    except DevOpsCLIError as exc:
        logger.debug("No details of the job %s in %s: %s", job_id, repo, exc)
        return "failed step not available"
    names = [
        f"`{sanitize_public_text(str(step.get('name') or 'unknown'))}`"
        for step in (job or {}).get("steps") or ()
        if step.get("conclusion") == "failure"
    ]
    return f"failed step {', '.join(names)}" if names else "no failed step"


def _failed_check_lines(
    session: GitHubSession, repo: str, check: PRCheckItem, *, read_log: bool
) -> tuple[str, str]:
    """The list entry of the failed check `check`, and the fenced error lines of its log, or an
    empty text with the reason in the entry."""
    name = sanitize_public_text(check.name)
    job = _ACTIONS_JOB_RE.search(check.link)
    if job is None:
        return f"- `{name}`: no GitHub Actions job.", ""
    entry = f"- `{name}`: {_failed_step_text(session, repo, job[1])}"
    if not read_log:
        return f"{entry}; log not read.", ""
    try:
        read = fetch_job_log(repo, job[1], timeout=CONST_ROADMAP_INCIDENT_LOG_TIMEOUT_SECONDS)
    except DevOpsCLIError as exc:
        logger.debug("No log of the job %s in %s: %s", job[1], repo, exc)
        read = None
    if read is None or read.returncode != 0 or not read.stdout.strip():
        return f"{entry}; log is not available.", ""
    text = "\n".join(_error_log_lines(read.stdout))
    if not text:
        return f"{entry}; no error line in the log.", ""
    fence = code_fence(text)
    return f"{entry}.", f"Last error lines of `{name}`:\n\n{fence}\n{text}\n{fence}"


def _failed_checks_evidence(
    session: GitHubSession, repo: str, head_sha: str, failed: Sequence[PRCheckItem]
) -> str:
    """The section of an incident body that names each failed check of the head commit with its
    failed steps, and then the error lines of the first
    `CONST_ROADMAP_INCIDENT_FAILED_LOGS` checks (#11588)."""
    found = [
        _failed_check_lines(
            session, repo, check, read_log=number <= CONST_ROADMAP_INCIDENT_FAILED_LOGS
        )
        for number, check in enumerate(failed, start=1)
    ]
    entries = "\n".join(entry for entry, _ in found)
    blocks = [block for _, block in found if block]
    return "\n\n".join([f"Failed checks of `{head_sha[:7]}`:", entries, *blocks])


def _read_workflow_runs_by_suite(
    session: GitHubSession, repo: str, head_sha: str
) -> Mapping[int, Mapping[str, Any]]:
    """The workflow runs of the head commit of `main`, indexed by `check_suite_id`. A read that
    fails, or a reply with no list, gives an empty index, so each red check files its incident."""
    try:
        answer = session.rest(
            "GET",
            f"/repos/{repo}/actions/runs?head_sha={head_sha}&per_page={DEFAULT_GH_REST_PER_PAGE}",
        )
    except GitHubOperationError as exc:
        logger.debug("Skipping workflow-run read for %s at %s: %s", repo, head_sha, exc)
        return {}
    runs = answer.get("workflow_runs") if isinstance(answer, Mapping) else None
    if not isinstance(runs, list):
        return {}
    return {
        run["check_suite_id"]: run
        for run in runs
        if isinstance(run, Mapping)
        and isinstance(run.get("check_suite_id"), int)
        and run["check_suite_id"] > 0
    }


def _is_incident_suppressed(run: Mapping[str, Any] | None, now: datetime) -> bool:
    """Whether the incident step suppresses the incident of a red required check whose workflow
    run is `run`. The step suppresses only on evidence of an unfinished run, or of a completed
    first attempt that ended less than the grace window ago (#12317)."""
    if run is None:
        return False
    if run.get("status") != "completed":
        return True
    if run.get("run_attempt") != 1:
        return False
    updated = run.get("updated_at")
    if not isinstance(updated, str):
        return False
    try:
        ended = datetime.fromisoformat(updated)
    except ValueError:
        return False
    if ended.tzinfo is None or now.tzinfo is None:
        return False
    return now - ended < timedelta(minutes=CONST_ROADMAP_INCIDENT_TRANSIENT_RERUN_GRACE_MINUTES)


def evaluate_required_check_triggers(
    session: GitHubSession,
    repo: str,
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
) -> list[IncidentSignal]:
    """Detect failed required check runs on `main` (ignoring non-required checks).

    The body of a new incident names each failed check of the head commit, the checks that no rule
    requires first: a required check that joins other jobs names no cause (#11588).
    """
    if not triggers.red_required_check or "/" not in repo:
        return []
    owner, repo_name = repo.split("/", 1)
    try:
        branch_info = session.rest("GET", f"/repos/{repo}/branches/{CONST_GIT_MAIN_BRANCH}")
        required = read_required_check_names(session, repo, CONST_GIT_MAIN_BRANCH)
    except GitHubOperationError as exc:
        logger.debug("Skipping required-check evaluation for %s: %s", repo, exc)
        return []
    head = (branch_info or {}).get("commit") or {}
    head_sha = str(head.get("sha") or "")
    if not head_sha or not required:
        return []
    verdict = read_check_runs(owner, repo_name, head_sha, session=session)
    # The head commit of `main` is the episode of a red check: the job reads the check at the run
    # time, so the run time changes on each run of one episode (#9613). The episode text names
    # the commit date too, because the repeat guard of the store leaves out a commit SHA (#6194).
    committed = str(((head.get("commit") or {}).get("committer") or {}).get("date") or "")
    episode_text = f"The check failed on commit `{head_sha[:7]}` of `{CONST_GIT_MAIN_BRANCH}`" + (
        f", committed at {committed}." if committed else "."
    )
    failed = sorted(
        (item for item in verdict.items if item.bucket == CheckBucket.FAIL),
        key=lambda item: item.name in required,
    )
    # Each red required check of the commit has the same evidence, so one read serves all.
    evidence = cache(partial(_failed_checks_evidence, session, repo, head_sha, failed))
    workflow_runs = (
        _read_workflow_runs_by_suite(session, repo, head_sha)
        if any(item.name in required for item in failed)
        else {}
    )
    signals: list[IncidentSignal] = []
    for item in failed:
        if item.name in required and not _is_incident_suppressed(
            workflow_runs.get(item.check_suite_id), now
        ):
            safe_name = sanitize_public_text(item.name)
            signals.append(
                IncidentSignal(
                    incident_class="red_required_check",
                    class_key=f"red-check:{safe_name}",
                    title=sanitize_public_text(f"fix(ci): incident on required check {safe_name}"),
                    summary=sanitize_public_text(
                        f"Required check `{safe_name}` failed on `{CONST_GIT_MAIN_BRANCH}` ({head_sha[:7]})."
                    ),
                    details=f"Check `{safe_name}` concluded `{item.state or 'failure'}`",
                    occurred_at=now.isoformat(),
                    episode=head_sha,
                    episode_text=episode_text,
                    evidence=evidence,
                )
            )
    return signals


def evaluate_revert_commit_triggers(
    session: GitHubSession,
    repo: str,
    triggers: RoadmapIncidentJobTriggersConfig,
    *,
    now: datetime,
) -> list[IncidentSignal]:
    """Detect recent revert commits on `main`."""
    if not triggers.revert_on_main or "/" not in repo:
        return []
    try:
        commits = session.rest(
            "GET", f"/repos/{repo}/commits?sha={CONST_GIT_MAIN_BRANCH}&per_page=20"
        )
    except GitHubOperationError as exc:
        logger.debug("Skipping revert commit check for %s: %s", repo, exc)
        return []
    if not isinstance(commits, list):
        return []
    signals: list[IncidentSignal] = []
    for entry in commits:
        if not isinstance(entry, dict):
            continue
        sha = str(entry.get("sha") or "")
        commit_obj = entry.get("commit") or {}
        message = str(commit_obj.get("message") or "").splitlines()[0]
        if sha and _REVERT_COMMIT_RE.search(message):
            occurred = str(((commit_obj.get("committer") or {}).get("date")) or now.isoformat())
            short_sha = sha[:7]
            safe_subject = sanitize_public_text(message)
            signals.append(
                IncidentSignal(
                    incident_class="revert_on_main",
                    class_key=f"revert:{short_sha}",
                    title=sanitize_public_text(f"fix(ci): incident on revert commit {short_sha}"),
                    summary=sanitize_public_text(
                        f"Revert commit `{short_sha}` on `{CONST_GIT_MAIN_BRANCH}`: {safe_subject}"
                    ),
                    details=f"Commit `{short_sha}`",
                    occurred_at=occurred,
                    file_once=True,
                    post_repeat_comment=False,
                )
            )
    return signals


def _safe_rest_list(session: GitHubSession, path: str) -> list[dict[str, Any]]:
    try:
        payload = session.rest("GET", path)
    except GitHubOperationError:
        return []
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def build_incident_timeline(
    session: GitHubSession,
    repo: str,
    env_tree_repo: str | None,
    alerts: Sequence[Mapping[str, Any]],
    *,
    max_entries: int = 5,
) -> list[tuple[str, str, str]]:
    """Build sorted chronological UTC timeline rows `(time_utc, source, event)` from alerts, releases, and env-tree k8s/ commits."""
    rows: list[tuple[str, str, str]] = []
    for alert in alerts[:max_entries]:
        labels = allowlisted_alert_labels(alert.get("labels") or {})
        name = labels.get("alertname") or "Alert"
        rows.append(
            (str(alert.get("startsAt") or ""), "alert", sanitize_public_text(f"Alert {name}"))
        )

    for rel in _safe_rest_list(session, f"/repos/{repo}/releases?per_page={max_entries}"):
        tag = str(rel.get("tag_name") or "")
        published = str(rel.get("published_at") or rel.get("created_at") or "")
        if tag:
            rows.append((published, "release", sanitize_public_text(f"Release {tag}")))

    if env_tree_repo:
        for item in _safe_rest_list(
            session, f"/repos/{env_tree_repo}/commits?path=k8s&per_page={max_entries}"
        ):
            sha = str(item.get("sha") or "")[:7]
            commit_obj = item.get("commit") or {}
            subject = str(commit_obj.get("message") or "").splitlines()[0]
            date_str = str((commit_obj.get("committer") or {}).get("date") or "")
            if sha:
                rows.append(
                    (date_str, "k8s_commit", sanitize_public_text(f"k8s/ commit {sha}: {subject}"))
                )

    rows.sort(key=lambda row: row[0])
    return rows


def _render_incident_body(
    signal: IncidentSignal,
    timeline: Sequence[tuple[str, str, str]],
) -> str:
    class_marker = f"<!-- {INCIDENT_SEARCH_MARKER}: {signal.class_key} -->"
    marker_line = f"<!-- {INCIDENT_SEARCH_MARKER} -->"
    timeline_lines = (
        "\n".join(
            f"| {sanitize_public_text(t)} | {sanitize_public_text(src)} | {sanitize_public_text(ev)} |"
            for t, src, ev in timeline
        )
        or "| - | - | No timeline events collected |"
    )
    details = [signal.details, *([signal.evidence()] if signal.evidence else [])]
    raw_body = (
        f"{INCIDENT_BODY_HEADING}{signal.incident_class})\n\n"
        f"{signal.summary}\n\n"
        f"{'\n\n'.join(details)}\n\n"
        "### Timeline (UTC)\n\n"
        "| Time (UTC) | Source | Event |\n"
        "| :--- | :--- | :--- |\n"
        f"{timeline_lines}\n\n"
        f"{marker_line}\n"
        f"{class_marker}\n"
    )
    return sanitize_public_text(raw_body)


def _newest_signal_of_each_class(signals: Sequence[IncidentSignal]) -> list[IncidentSignal]:
    """One signal for each class key, in the order of the first signal of each class: the
    signal that started last. Two alerts of one class, such as two critical alerts with no node
    and no service, would else write their two episodes in turn on each run (#9613)."""
    oldest = datetime.min.replace(tzinfo=UTC)
    newest: dict[str, IncidentSignal] = {}
    for signal in signals:
        held = newest.get(signal.class_key)
        started = _parse_iso_datetime(signal.occurred_at) or oldest
        if held is None or started > (_parse_iso_datetime(held.occurred_at) or oldest):
            newest[signal.class_key] = signal
    return list(newest.values())


def _log_planned_signals(signals: Sequence[IncidentSignal]) -> None:
    """Log one INFO line for each planned signal in mode `plan` (#8872)."""
    for signal in signals:
        logger.info(
            "Planned incident signal: class=%s key=%s",
            signal.incident_class,
            signal.class_key,
        )


def _publish_incident_signals(
    gh_client: GitHubClient,
    repo: str,
    signals: Sequence[IncidentSignal],
    timeline: Sequence[tuple[str, str, str]],
    *,
    commander: str | None,
    issue_repo: str,
) -> tuple[list[IssueName], list[IssueName]]:
    """File or comment on the incident issue for the newest signal of each class: of an alert of
    the cluster in `issue_repo`, and of each other class in `repo` (#11281)."""
    opened: list[IssueName] = []
    commented: list[IssueName] = []
    earlier = (
        None
        if issue_repo == repo
        else EarlierIssues(repo, gh_client.search_issue_bodies(repo, INCIDENT_SEARCH_MARKER))
    )
    for signal in _newest_signal_of_each_class(signals):
        class_marker = f"<!-- {INCIDENT_SEARCH_MARKER}: {signal.class_key} -->"
        # The body of the issue holds the summary, and the comment holds no run time, so the
        # shared writer posts it once for each episode of the class on the open issue (#6193,
        # #9613). The comment names the episode, so the repeat guard of the store (#6194) reads
        # a new episode as a new text.
        repeat_comment = sanitize_public_text(
            f"Incident trigger `{signal.class_key}` remains active. {signal.episode_text}".rstrip()
        )
        facts = {"class_key": signal.class_key}
        if signal.episode:
            facts["episode"] = signal.episode
        assignees = (commander,) if (signal.assign_commander and commander) else ()
        moves = signal.incident_class in _CLUSTER_ALERT_CLASSES
        alarm = raise_incident_alarm(
            gh_client,
            issue_repo if moves else repo,
            search_marker=INCIDENT_SEARCH_MARKER,
            marker=class_marker,
            title=signal.title,
            body=partial(_render_incident_body, signal, timeline),
            repeat_comment=repeat_comment,
            labels=signal.labels,
            facts=facts,
            assignees=assignees,
            post_repeat_comment=signal.post_repeat_comment,
            earlier=earlier if moves else None,
            file_once=signal.file_once,
        )
        name = _issue_name(alarm.repo, alarm.number, seen_from=repo)
        if alarm.filed:
            opened.append(name)
        elif alarm.commented:
            commented.append(name)
        if _comment_new_warning_objects(gh_client, signals, signal, class_marker, alarm):
            if name not in commented and not alarm.filed:
                commented.append(name)
    return opened, commented


def _comment_new_warning_objects(
    client: GitHubClient,
    signals: Sequence[IncidentSignal],
    newest: IncidentSignal,
    class_marker: str,
    alarm: Alarm,
) -> bool:
    """Write one event comment on the open warning ticket for each object of the class that its
    body does not name (#10359). The facts of the comment are the class key and the object, so the
    shared writer drops a repeat, also a repeat in a new episode of the object. Return whether the
    job wrote a comment."""
    if newest.post_repeat_comment:
        return False
    wrote = False
    objects = {
        signal.object_labels
        for signal in signals
        if signal.class_key == newest.class_key and signal.object_labels
    }
    for labels in sorted(objects):
        if all(f"'{key}': '{value}'" in alarm.body for key, value in labels):
            continue
        text = _object_text(labels)
        posted = post_client_job_comment(
            alarm.repo,
            alarm.number,
            JobComment(
                job=CommentJob.INCIDENT,
                key=class_marker,
                kind=CommentKind.EVENT,
                body=sanitize_public_text(
                    f"Incident trigger `{newest.class_key}` has a new object: {text}."
                ),
                facts={"class_key": newest.class_key, "object": text},
            ),
            client=client,
        )
        wrote = wrote or posted
    return wrote


_QUIET_WINDOW: Final[str] = "24h"
_REOPEN_WAIT_SECONDS: Final[int] = 24 * 3600
# The class key of a warning alert issue (#11327): the alert name, then `ns=` and `node=` when the
# alert has these labels. A namespace holds no colon, so the parse is exact. A node holds a scrape
# address or the URL of a probe target, so it accepts any text with no double quote, no backslash
# and no white space.
_WARNING_CLASS_KEY: Final[re.Pattern[str]] = re.compile(
    r"warning:[A-Za-z0-9_]+"
    rf"(?::ns=(?P<namespace>(?:[A-Za-z0-9_.-]|{CONST_MASKED_HOST})+))?"
    r"(?::node=(?P<node>[^\"\\\s]+))?"
)
# The class key in the marker of an incident body (`_render_incident_body`).
_CLASS_KEY: Final[re.Pattern[str]] = re.compile(rf"<!-- {INCIDENT_SEARCH_MARKER}: (?P<key>.+?) -->")


def incident_class(body: str) -> str | None:
    """The class key of the incident issue with the text `body`, such as `warning:TargetDown`, or
    None when the incident step did not write the text."""
    if not body.lstrip().startswith(INCIDENT_BODY_HEADING):
        return None
    found = _CLASS_KEY.search(body)
    return found.group("key") if found is not None else None


def _quiet_query(body: str, alertname: str) -> str | None:
    """The quiet query of the alert issue with the text `body` and the alert `alertname`, or None
    when the issue names no safe class (#11327).

    The query reads `ALERTS` of the last 24 hours and matches `alertname` and
    `alertstate="firing"`, so a series that is only `pending` is no alert. A class `warning:` also
    matches the `namespace` and the `node` that its key names, and it leaves out a value that holds
    the mask `CONST_MASKED_HOST`, because no series holds that value. No other class adds a
    matcher. A value with a character that can change the query gives None."""
    if re.fullmatch(r"[A-Za-z0-9_]+", alertname) is None:
        return None
    found = _CLASS_KEY.search(body)
    if found is None:
        return None
    matchers = [f'alertname="{alertname}"', 'alertstate="firing"']
    key = found.group("key")
    if key.startswith("warning:"):
        parsed = _WARNING_CLASS_KEY.fullmatch(key)
        if parsed is None:
            return None
        matchers.extend(
            f'{label}="{value}"'
            for label in ("namespace", "node")
            if (value := parsed.group(label)) and CONST_MASKED_HOST not in value
        )
    return f"max_over_time(ALERTS{{{','.join(matchers)}}}[{_QUIET_WINDOW}])"


def _has_series(prometheus_url: str, query: str) -> bool:
    """Whether the instant `query` gives at least one series. A failed read raises the error."""
    try:
        with PrometheusClient(
            prometheus_url,
            EgressLevel.PRIVATE,
            timeout=CONST_ROADMAP_INCIDENT_PROMETHEUS_TIMEOUT_SECONDS,
        ) as client:
            return bool(PrometheusQueryResult.from_instant_response(client.query(query)).series)
    except PrometheusContentTypeError as exc:
        raise ConfigurationError(f"prometheus.url: {exc}") from exc


def _names_in_closing_pull(client: GitHubClient, repo: str, number: int, *, pull_repo: str) -> bool:
    """Whether an open pull request of `pull_repo` puts a closing keyword before issue `number` of
    `repo`. A pull request of another repository names the issue as `owner/name#<number>`."""
    name = f"#{number}" if pull_repo == repo else f"{repo}#{number}"
    reference = re.compile(
        rf"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+{re.escape(name)}\b", re.I
    )
    for found in client.search_open_items(pull_repo, name, limit=20):
        if found.is_pull_request and reference.search(
            client.get_pull_status(pull_repo, found.number).body
        ):
            return True
    return False


def close_quiet_alert_issues(
    client: GitHubClient,
    repo: str,
    *,
    prometheus_url: str,
    now: datetime,
    pull_repos: Sequence[str] = (),
) -> list[int]:
    """Close each open alert issue whose alert did not fire for 24 hours (#10577, #11327).

    The issue holds the body of the incident job, and `_quiet_query` gives the query of its class:
    the alert name, the state `firing`, and the namespace and the node of a warning class. The
    query must give no series while the same query for `Watchdog` gives one, so a broken read closes
    nothing. An issue whose class is unsafe gets no query and stays open. An open pull request of
    `repo` or of `pull_repos` that names the issue with a closing keyword, and a reopen less than 24
    hours old, keep it open, and so does a close-after marker in the future (#10579). The comment
    names the query. The Service files a new issue when the alert fires again."""
    from devops_cli.lang import MESSAGES
    from devops_cli.roadmap.stage.stage_plan_checks import alert_name, is_incident_body

    window = _QUIET_WINDOW
    if not _has_series(prometheus_url, f'max_over_time(ALERTS{{alertname="Watchdog"}}[{window}])'):
        return []
    closed: list[int] = []
    for hit in client.search_issue_bodies(repo, INCIDENT_SEARCH_MARKER):
        body = hit.body or ""
        name = alert_name(body) if hit.state == "open" and is_incident_body(body) else None
        query = None if name is None else _quiet_query(body, name)
        if query is None:
            continue
        if _has_series(prometheus_url, query):
            continue
        reopened = client.last_reopened_at(repo, hit.number)
        if reopened is not None and (now - reopened).total_seconds() < _REOPEN_WAIT_SECONDS:
            continue
        if any(
            _names_in_closing_pull(client, repo, hit.number, pull_repo=pull_repo)
            for pull_repo in dict.fromkeys((repo, *pull_repos))
        ):
            continue
        not_before = close_after_time(client.list_issue_comments(repo, hit.number))
        if not_before is not None and now < not_before:
            continue
        post_client_job_comment(
            repo,
            hit.number,
            JobComment(
                job=CommentJob.INCIDENT,
                key=f"<!-- {INCIDENT_SEARCH_MARKER}: quiet-close -->",
                kind=CommentKind.EVENT,
                body=MESSAGES.roadmap.incident_closed_quiet_alert.format(alert=name, query=query),
                facts={"alert": name, "window": window},
            ),
            client=client,
        )
        client.close_issue(repo, hit.number)
        logger.info(MESSAGES.roadmap.incident_closed_quiet_alert_log, hit.number, name)
        closed.append(hit.number)
    return closed


def run_incident_job(
    repo: str,
    *,
    config: RoadmapIncidentConfig,
    now: datetime | None = None,
    slo_budget_states: Sequence[Mapping[str, Any]] = (),
    client: GitHubClient | None = None,
    include_global_triggers: bool = True,
    include_repo_triggers: bool = True,
    include_slo_triggers: bool | None = None,
    prometheus_url: str | None = None,
    slo_dir: Path | None = None,
    issue_repo: str | None = None,
) -> IncidentRunResult:
    """Evaluate incident triggers for `repo` and file/comment only in mode `on` (#5477, #8897).
    `include_global_triggers` evaluates Alertmanager triggers of the cluster,
    `include_slo_triggers` (defaulting to `include_global_triggers`) evaluates SLO-budget triggers,
    and `include_repo_triggers` evaluates required-check and revert-commit triggers of `repo`
    (#9192, #7805). Each Alertmanager read waits at most
    `CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS` for an answer. A new issue, and an open
    issue with no assignee, gets `config.commander` as its assignee (#9469, #9613). Each episode
    of a class writes one event comment on its open issue (#9613). A Sloth `page` alert passes the
    low-sample guard of `evaluate_sloth_page_triggers`, which reads `prometheus_url` and the specs
    of `slo_dir`; a failed count raises after the other signals are reported (#10320).
    `issue_repo` holds the issues of the cluster alerts, and `repo` holds them when it is None
    (#11281)."""
    if config.mode == "off":
        return IncidentRunResult(mode=config.mode)

    current_time = now or datetime.now(UTC)
    session = get_github_session()
    gh_client = client or session.client

    alerts: list[dict[str, Any]] = []
    silences: list[dict[str, Any]] = []
    signals: list[IncidentSignal] = []
    uncounted: DevOpsCLIError | None = None
    if include_global_triggers:
        if config.alertmanager_url:
            alerts, silences = fetch_alertmanager_state(
                config.alertmanager_url, timeout=CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS
            )
        signals.extend(
            evaluate_alertmanager_triggers(alerts, silences, config.triggers, now=current_time)
        )
        page_signals, uncounted = evaluate_sloth_page_triggers(
            alerts,
            silences,
            config.triggers,
            now=current_time,
            prometheus_url=prometheus_url,
            slo_dir=slo_dir or DEFAULT_SLO_SPECS_DIR,
            is_public=partial(_is_public_repository, session) if config.mode == "on" else None,
        )
        signals.extend(page_signals)
    run_slo = include_global_triggers if include_slo_triggers is None else include_slo_triggers
    if run_slo:
        signals.extend(
            evaluate_slo_budget_triggers(slo_budget_states, config.triggers, now=current_time)
        )

    if include_repo_triggers:
        signals.extend(
            evaluate_required_check_triggers(session, repo, config.triggers, now=current_time)
        )
        signals.extend(
            evaluate_revert_commit_triggers(session, repo, config.triggers, now=current_time)
        )
    alert_repo = issue_repo or repo
    opened: list[IssueName] = []
    commented: list[IssueName] = []
    if config.mode == "plan":
        _log_planned_signals(signals)
    elif config.mode == "on" and signals:
        timeline = build_incident_timeline(session, repo, config.env_tree_repo, alerts)
        opened, commented = _publish_incident_signals(
            gh_client,
            repo,
            signals,
            timeline,
            commander=config.commander,
            issue_repo=alert_repo,
        )
    closed: list[IssueName] = []
    if config.mode == "on" and include_global_triggers and prometheus_url:
        homes = tuple(dict.fromkeys((alert_repo, repo)))
        closed = [
            _issue_name(home, number, seen_from=repo)
            for home in homes
            for number in close_quiet_alert_issues(
                gh_client, home, prometheus_url=prometheus_url, now=current_time, pull_repos=homes
            )
        ]
    if uncounted is not None:
        raise uncounted
    return IncidentRunResult(
        mode=config.mode,
        planned_signals=tuple(signals),
        opened=opened,
        commented=commented,
        closed=closed,
    )
