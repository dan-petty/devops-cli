"""Find the pods of an Argo Workflow that ended late after their last pytest summary (#9954).

The trial runs of WorkflowTemplate `branch-gate` held shard pods whose `main` container ended 21 to
425 s after the pytest summary line of its log. This module holds the pure logic of the check that
`devops k8s argo-late-pod-check` runs. It works on the JSON mappings of the Kubernetes API, so a
fixture and a live API object go through the same code.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from devops_cli.config.constants import (
    CONST_ARGO_DEFAULT_LOG_CONTAINER,
    CONST_ARGO_LATE_POD_THRESHOLD_SECONDS,
)
from devops_cli.core.timestamps import parse_iso_utc

# The pytest summary line of a shard log: `=== 1984 passed in 124.67s ===` (`k8s/devops/
# workflowtemplate-branch-gate.yaml:374`, the `DETAIL` of the shard).
_SUMMARY_PATTERN = re.compile(r"^=+ .*(?:passed|failed|error).* in [0-9.]+s")
# A log line with the RFC3339 timestamp that `kubectl logs --timestamps` adds to each line.
_TIMESTAMP_PATTERN = re.compile(r"^(?P<stamp>\S+)\s+(?P<text>.*)$")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class LatePod:
    """A pod whose `main` container ended more than the threshold after its last pytest summary."""

    name: str
    namespace: str | None
    started_at: datetime | None
    finished_at: datetime
    summary_at: datetime
    delay_seconds: float
    events: tuple[Mapping[str, Any], ...]


def _optional_time(value: Any) -> datetime | None:
    """Parse an RFC3339 value of the API, or None when it is empty or not a timestamp."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return parse_iso_utc(value)
    except ValueError:
        return None


def _metadata(obj: Mapping[str, Any]) -> Mapping[str, Any]:
    meta = obj.get("metadata")
    return meta if isinstance(meta, Mapping) else {}


def pytest_summary_time(log: str) -> datetime | None:
    """The time of the last pytest summary line of a timestamped `main` container log.

    A line counts when its text, after the RFC3339 timestamp prefix, matches the summary pattern
    of the shard (`_SUMMARY_PATTERN`). The timestamp prefix can hold nanoseconds; `parse_iso_utc`
    drops them. A line without a timestamp, or with a prefix that is no timestamp, is skipped.
    """
    found: datetime | None = None
    for raw in log.splitlines():
        line = raw.rstrip("\r")
        match = _TIMESTAMP_PATTERN.match(line)
        if match is None or _SUMMARY_PATTERN.match(match.group("text")) is None:
            continue
        try:
            found = parse_iso_utc(match.group("stamp"))
        except ValueError:
            continue
    return found


def main_container_times(pod: Mapping[str, Any]) -> tuple[datetime | None, datetime | None]:
    """The `startedAt` and `finishedAt` of the terminated `main` container of `pod`.

    Returns `(None, None)` when the pod has no `main` entry in `status.containerStatuses`, or
    when that entry holds no terminated state.
    """
    status = pod.get("status")
    if not isinstance(status, Mapping):
        return None, None
    for entry in status.get("containerStatuses") or []:
        if not isinstance(entry, Mapping) or entry.get("name") != CONST_ARGO_DEFAULT_LOG_CONTAINER:
            continue
        state = entry.get("state")
        terminated = state.get("terminated") if isinstance(state, Mapping) else None
        if not isinstance(terminated, Mapping):
            return None, None
        return _optional_time(terminated.get("startedAt")), _optional_time(
            terminated.get("finishedAt")
        )
    return None, None


def event_time(event: Mapping[str, Any]) -> datetime | None:
    series = event.get("series")
    series_time = series.get("lastObservedTime") if isinstance(series, Mapping) else None
    for value in (
        event.get("eventTime"),
        event.get("lastTimestamp"),
        series_time,
        event.get("firstTimestamp"),
        _metadata(event).get("creationTimestamp"),
    ):
        parsed = _optional_time(value)
        if parsed is not None:
            return parsed
    return None


def _event_sort_key(event: Mapping[str, Any]) -> tuple[bool, datetime]:
    when = event_time(event)
    return (when is None, when or _EPOCH)


def pod_events(
    pod: Mapping[str, Any], events: Sequence[Mapping[str, Any]]
) -> list[Mapping[str, Any]]:
    """The events of `pod`, in the order of their event time when they hold one.

    An event counts when its `involvedObject` is a Pod that names the pod or its UID.
    """
    meta = _metadata(pod)
    name = meta.get("name")
    uid = meta.get("uid")
    matched: list[Mapping[str, Any]] = []
    for event in events:
        ref = event.get("involvedObject")
        if not isinstance(ref, Mapping) or ref.get("kind") != "Pod":
            continue
        if (name and ref.get("name") == name) or (uid and ref.get("uid") == uid):
            matched.append(event)
    return sorted(matched, key=_event_sort_key)


def late_pod(
    pod: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    log: str,
) -> LatePod | None:
    """The late-pod finding of one pod, or None when the pod is on time or not a finding.

    A pod with no pytest summary, or with no terminated `main` container, gives None. So does a
    pod whose `main` container ended at or before the threshold after its last summary.
    """
    summary_at = pytest_summary_time(log)
    if summary_at is None:
        return None
    started_at, finished_at = main_container_times(pod)
    if finished_at is None:
        return None
    delay = (finished_at - summary_at).total_seconds()
    if delay <= CONST_ARGO_LATE_POD_THRESHOLD_SECONDS:
        return None
    meta = _metadata(pod)
    name = meta.get("name")
    namespace = meta.get("namespace")
    return LatePod(
        name=str(name) if name is not None else "",
        namespace=str(namespace) if namespace is not None else None,
        started_at=started_at,
        finished_at=finished_at,
        summary_at=summary_at,
        delay_seconds=delay,
        events=tuple(pod_events(pod, events)),
    )
