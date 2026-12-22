"""Link open alert issues that share the same cause key (#10582)."""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal

from devops_cli.config.constants import CONST_ROADMAP_ALERT_CAUSE_COMMENT_MARKER

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import RoadmapStore

ALERT_CAUSE_WINDOW = timedelta(hours=24)
ALERT_CAUSE_COMMENT_MARKER = CONST_ROADMAP_ALERT_CAUSE_COMMENT_MARKER

_LABELS_LINE = re.compile(r"^Labels:\s*(.+?)\s*$", re.MULTILINE)
_KV_PAIR = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*([^,\s]+)")

PodReader = Callable[[str, str], Any]


@dataclass(frozen=True)
class AlertCauseKey:
    """Identity of the failing workload or Job behind an alert issue."""

    namespace: str
    kind: Literal["job", "pod"]
    name: str


def parse_alert_labels(body: str) -> dict[str, str] | None:
    """Extract the label map from an alert issue's `Labels:` line, or `None` if absent."""
    match = _LABELS_LINE.search(body)
    if match is None:
        return None
    raw = match.group(1).strip()
    if raw.startswith("{"):
        try:
            parsed = ast.literal_eval(raw)
        except SyntaxError, ValueError:
            return None
        if not isinstance(parsed, dict):
            return None
        return {str(k): str(v) for k, v in parsed.items()}
    pairs = {k: v.strip("'\"") for k, v in _KV_PAIR.findall(raw)}
    return pairs if pairs else None


def _owner_job_name(pod: Any) -> str | None:
    """Return the owner Job name from a pod dict or Kubernetes V1Pod object."""
    if pod is None:
        return None
    if isinstance(pod, dict):
        meta = pod.get("metadata") or {}
        owners = meta.get("ownerReferences") or meta.get("owner_references") or ()
        for ref in owners:
            if isinstance(ref, dict) and ref.get("kind") == "Job" and ref.get("name"):
                return str(ref["name"])
        return None
    meta = getattr(pod, "metadata", None)
    owners = getattr(meta, "owner_references", None) or ()
    for ref in owners:
        if getattr(ref, "kind", None) == "Job" and getattr(ref, "name", None):
            return str(ref.name)
    return None


def cause_key(issue_body: str, *, pod_reader: PodReader | None = None) -> AlertCauseKey | None:
    """Return the cause key of an alert issue body, or `None` if not an alert or lacking identity."""
    labels = parse_alert_labels(issue_body)
    if labels is None:
        return None
    namespace = labels.get("namespace", "").strip()
    job_name = labels.get("job_name", "").strip()
    if job_name:
        return AlertCauseKey(namespace=namespace, kind="job", name=job_name)
    pod_name = labels.get("pod", "").strip()
    if not pod_name:
        return None
    owner_job = _owner_job_name(pod_reader(namespace, pod_name)) if pod_reader is not None else None
    if owner_job:
        return AlertCauseKey(namespace=namespace, kind="job", name=owner_job)
    return AlertCauseKey(namespace=namespace, kind="pod", name=pod_name)


def find_alert_cause_match(
    target_body: str,
    target_created_at: datetime,
    candidates: Iterable[Any],
    *,
    target_number: int | None = None,
    pod_reader: PodReader | None = None,
    window: timedelta = ALERT_CAUSE_WINDOW,
) -> Any | None:
    """Return the oldest open alert candidate within `window` sharing the target's cause key."""
    target_key = cause_key(target_body, pod_reader=pod_reader)
    if target_key is None:
        return None

    matches: list[Any] = []
    for candidate in candidates:
        number = getattr(candidate, "number", None)
        if target_number is not None and number == target_number:
            continue
        state = str(getattr(candidate, "state", "open")).lower()
        if state != "open":
            continue
        created_at = getattr(candidate, "created_at", None)
        if not isinstance(created_at, datetime):
            continue
        age = target_created_at - created_at
        if age < timedelta(0) or age > window:
            continue
        body = str(getattr(candidate, "body", "") or "")
        if cause_key(body, pod_reader=pod_reader) == target_key:
            matches.append(candidate)

    if not matches:
        return None
    return min(matches, key=lambda c: (c.created_at, getattr(c, "number", 0)))


def link_alert_issue(store: RoadmapStore, new_number: int, match_number: int) -> None:
    """Comment on `new_number` naming `match_number` as a possible duplicate and set it as parent."""
    from devops_cli.roadmap.stores.comment_registry import (
        CommentJob,
        CommentKind,
        CommentTarget,
        JobComment,
    )

    body = (
        f"{ALERT_CAUSE_COMMENT_MARKER}\n"
        f"Possible duplicate of #{match_number}: both alert issues share the same cause key."
    )
    store.job_comment(
        CommentTarget.issue(new_number),
        JobComment(
            job=CommentJob.INTAKE,
            key=f"alert-cause-{new_number}-{match_number}",
            kind=CommentKind.EVENT,
            body=body,
        ),
    )
    store.add_sub_issue(match_number, new_number)


def link_matching_alert_cause(
    store: RoadmapStore,
    *,
    number: int,
    body: str,
    created_at: datetime | None,
    pod_reader: PodReader | None = None,
) -> int | None:
    """Find and link an older matching open alert issue for `number`, returning its number if linked."""
    if created_at is None or cause_key(body, pod_reader=pod_reader) is None:
        return None
    candidates = store.list_issues(state="open") if hasattr(store, "list_issues") else ()
    match = find_alert_cause_match(
        body,
        created_at,
        candidates,
        target_number=number,
        pod_reader=pod_reader,
    )
    if match is None:
        return None
    match_number = int(match.number)
    link_alert_issue(store, number, match_number)
    return match_number
