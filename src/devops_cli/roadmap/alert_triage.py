"""Refresh stale alert triage comments when live Prometheus ALERTS labels change (#10583)."""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from devops_cli.config.constants import CONST_ROADMAP_ALERT_LABELS_COMMENT_MARKER
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.roadmap.incident import allowlisted_alert_labels
from devops_cli.roadmap.item_comments import SUPERSEDED_COMMENT_MARKER

ALERT_LABELS_COMMENT_MARKER = CONST_ROADMAP_ALERT_LABELS_COMMENT_MARKER
ALERT_LABELS_JSON_RE = re.compile(r"```json\s*(\[.*?\])\s*```", re.DOTALL)
_LABELS_LINE_RE = re.compile(r"^Labels:\s*(\{.+?\})\s*$", re.MULTILINE)


class PrometheusQueryClient(Protocol):
    """Minimal Prometheus query protocol for live alert series reads."""

    def query(self, expr: str) -> Any: ...


@dataclass(frozen=True)
class AlertTriageResult:
    """Outcome of comparing live firing alert series against an alert issue."""

    changed: bool
    series: tuple[dict[str, str], ...] = ()
    superseded_ids: tuple[Any, ...] = ()
    error_class: str | None = None
    error: str | None = None


def parse_body_alert_labels(body: str) -> dict[str, str] | None:
    """Parse the allowlisted `Labels: {...}` dict from an incident issue body."""
    match = _LABELS_LINE_RE.search(body)
    if match is None:
        return None
    try:
        parsed = ast.literal_eval(match.group(1))
    except SyntaxError, ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    return allowlisted_alert_labels({str(k): str(v) for k, v in parsed.items()})


def _sort_series(series: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(series, key=lambda entry: sorted(entry.items()))


def _extract_series_from_response(response: Any) -> list[dict[str, str]]:
    """Extract allowlisted label dicts from a Prometheus instant query result."""
    if isinstance(response, list):
        raw_results = response
    elif isinstance(response, dict):
        data = response.get("data")
        if isinstance(data, dict) and isinstance(data.get("result"), list):
            raw_results = data["result"]
        elif isinstance(response.get("result"), list):
            raw_results = response["result"]
        else:
            raw_results = []
    else:
        raw_results = []

    filtered: list[dict[str, str]] = []
    for item in raw_results:
        if isinstance(item, dict):
            metric = item.get("metric", item)
            if isinstance(metric, dict):
                filtered.append(allowlisted_alert_labels(metric))
    return _sort_series(filtered)


def query_firing_alert_series(
    prom_client: PrometheusQueryClient, alert_name: str
) -> list[dict[str, str]]:
    """Query firing `ALERTS` series for `alert_name`, keeping only `ALLOWED_ALERT_LABELS`."""
    expr = f'ALERTS{{alertname="{alert_name}",alertstate="firing"}}'
    return _extract_series_from_response(prom_client.query(expr))


def _latest_recorded_series(comments: list[Any]) -> list[dict[str, str]] | None:
    """Return the latest live-label snapshot posted with `ALERT_LABELS_COMMENT_MARKER`."""
    for comment in reversed(comments):
        body = str(getattr(comment, "body", "") or "")
        if SUPERSEDED_COMMENT_MARKER in body or ALERT_LABELS_COMMENT_MARKER not in body:
            continue
        match = ALERT_LABELS_JSON_RE.search(body)
        if match is None:
            continue
        try:
            parsed = json.loads(match.group(1))
        except ValueError:
            continue
        if isinstance(parsed, list):
            return _sort_series(
                [allowlisted_alert_labels(e) for e in parsed if isinstance(e, dict)]
            )
    return None


def refresh_alert_triage(
    store: Any,
    *,
    issue_number: int,
    body: str,
    prom_client: PrometheusQueryClient,
) -> AlertTriageResult:
    """Compare live firing alert series against the issue body/comments and refresh triage if stale.

    Fails closed on Prometheus errors with `error_class="ci_infra"` and edits nothing.
    """
    body_labels = parse_body_alert_labels(body)
    if not body_labels or "alertname" not in body_labels:
        return AlertTriageResult(changed=False)

    alert_name = body_labels["alertname"]
    try:
        live_series = query_firing_alert_series(prom_client, alert_name)
    except (DevOpsCLIError, OSError, RuntimeError, ValueError) as exc:  # fail closed per #10583
        return AlertTriageResult(changed=False, error_class="ci_infra", error=str(exc))

    comments = list(store.comments_on(issue_number))
    baseline = _latest_recorded_series(comments)
    if baseline is None:
        baseline = _sort_series([body_labels])

    if live_series == baseline:
        return AlertTriageResult(changed=False, series=tuple(live_series))

    superseded: list[Any] = []
    for comment in comments:
        comment_body = str(getattr(comment, "body", "") or "")
        if SUPERSEDED_COMMENT_MARKER in comment_body:
            continue
        comment_id = getattr(comment, "id", None)
        if comment_id is None:
            continue
        store.edit_comment(comment_id, f"{SUPERSEDED_COMMENT_MARKER}\n{comment_body}")
        superseded.append(comment_id)

    payload = json.dumps(live_series, sort_keys=True, indent=2)
    comment_text = (
        f"{ALERT_LABELS_COMMENT_MARKER}\n"
        f"Live alert labels changed for `{alert_name}`. Current firing series:\n\n"
        f"```json\n{payload}\n```"
    )
    from devops_cli.roadmap.stores.comment_registry import (
        CommentJob,
        CommentKind,
        CommentTarget,
        JobComment,
    )

    store.job_comment(
        CommentTarget.issue(issue_number),
        JobComment(
            job=CommentJob.INCIDENT,
            key=f"alert-labels-{issue_number}-{len(superseded)}",
            kind=CommentKind.EVENT,
            body=comment_text,
        ),
    )
    return AlertTriageResult(
        changed=True,
        series=tuple(live_series),
        superseded_ids=tuple(superseded),
    )
