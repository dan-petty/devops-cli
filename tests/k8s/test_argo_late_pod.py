"""The pure logic of `devops k8s argo-late-pod-check` (#9954).

The tests work on the JSON mappings of the Kubernetes API, as both a fixture file and a live API
object give them.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from devops_cli.k8s.argo_late_pod import (
    late_pod,
    main_container_times,
    pod_events,
    pytest_summary_time,
)

POD_NAME = "branch-gate-abc-shard-1"
SUMMARY = "=== 1984 passed in 124.67s ==="
STARTED = "2026-12-15T12:00:00Z"
SUMMARY_AT = "2026-12-15T12:01:40Z"


def _pod(
    started: str = STARTED,
    finished: str | None = None,
    *,
    name: str = POD_NAME,
    uid: bool = True,
) -> dict[str, Any]:
    """A Pod mapping whose `main` container is running when `finished` is None, else terminated."""
    state: dict[str, Any] = {"running": {"startedAt": started}}
    if finished is not None:
        state = {"terminated": {"exitCode": 0, "startedAt": started, "finishedAt": finished}}
    metadata: dict[str, Any] = {"name": name, "namespace": "devops"}
    if uid:
        metadata["uid"] = "uid-1"
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": metadata,
        "status": {"phase": "Succeeded", "containerStatuses": [{"name": "main", "state": state}]},
    }


def _log(summary_line: str | None = SUMMARY_AT + " " + SUMMARY) -> str:
    lines = ["2026-12-15T12:00:01.000000000Z starting shard"]
    if summary_line is not None:
        lines.append(summary_line)
    lines.append("2026-12-15T12:02:01.000000000Z done")
    return "\n".join(lines) + "\n"


def _event(
    reason: str,
    *,
    kind: str = "Pod",
    name: str | None = POD_NAME,
    uid: str | None = None,
    event_time: str | None = None,
    last_timestamp: str | None = None,
) -> dict[str, Any]:
    ref: dict[str, Any] = {"kind": kind}
    if name is not None:
        ref["name"] = name
    if uid is not None:
        ref["uid"] = uid
    event: dict[str, Any] = {"involvedObject": ref, "reason": reason, "message": f"{reason} text"}
    if event_time is not None:
        event["eventTime"] = event_time
    if last_timestamp is not None:
        event["lastTimestamp"] = last_timestamp
    return event


def test_summary_time_is_the_prefix_of_the_last_summary_line() -> None:
    log = _log()
    log += "2026-12-15T12:01:39.123456789Z " + SUMMARY + "\n"
    log += "2026-12-15T12:01:41Z === 3 failed in 2.10s ===\n"
    assert pytest_summary_time(log) == datetime(2026, 12, 15, 12, 1, 41, tzinfo=UTC)


def test_summary_time_drops_the_nanoseconds_of_the_timestamp() -> None:
    log = _log("2026-12-15T12:01:40.123456789Z " + SUMMARY)
    assert pytest_summary_time(log) == datetime(2026, 12, 15, 12, 1, 40, 123456, tzinfo=UTC)


def test_summary_time_ignores_lines_with_no_timestamp_or_no_summary() -> None:
    assert pytest_summary_time("no timestamp " + SUMMARY + "\n") is None
    assert pytest_summary_time("2026-12-15T12:01:40Z a line with no summary\n") is None
    assert pytest_summary_time("2026-12-15T12:01:40Z INFO " + SUMMARY + "\n") is None
    assert pytest_summary_time("") is None


def test_main_container_times_come_from_the_terminated_main_entry() -> None:
    started, finished = main_container_times(_pod(STARTED, "2026-12-15T12:02:01Z"))
    assert (started, finished) == (
        datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC),
        datetime(2026, 12, 15, 12, 2, 1, tzinfo=UTC),
    )


def test_main_container_times_are_none_without_a_terminated_main() -> None:
    assert main_container_times(_pod()) == (None, None)
    other = {
        "status": {
            "containerStatuses": [
                {"name": "wait", "state": {"terminated": {"finishedAt": "2026-12-15T12:02:01Z"}}}
            ]
        }
    }
    assert main_container_times(other) == (None, None)
    assert main_container_times({}) == (None, None)


def test_a_delay_of_20_s_is_not_late_and_one_above_20_s_is_late() -> None:
    on_time = late_pod(_pod(STARTED, "2026-12-15T12:02:00Z"), [], _log())
    assert on_time is None
    finding = late_pod(_pod(STARTED, "2026-12-15T12:02:01Z"), [], _log())
    assert finding is not None
    assert finding.delay_seconds == 21.0
    assert finding.name == POD_NAME
    assert finding.summary_at == datetime(2026, 12, 15, 12, 1, 40, tzinfo=UTC)
    assert finding.finished_at == datetime(2026, 12, 15, 12, 2, 1, tzinfo=UTC)
    assert finding.started_at == datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)


def test_a_pod_with_no_summary_or_no_terminated_main_is_ignored() -> None:
    finished = "2026-12-15T12:04:00Z"
    assert late_pod(_pod(STARTED, finished), [], _log(None)) is None
    assert late_pod(_pod(STARTED, None), [], _log()) is None


def test_pod_events_filter_by_pod_name_or_uid_and_order_by_event_time() -> None:
    events = [
        _event("Scheduled", event_time="2026-12-15T12:00:05Z"),
        _event("Other", name="branch-gate-abc-shard-2"),
        _event("NotAPod", kind="Deployment"),
        _event("Started", uid="uid-1", event_time="2026-12-15T12:00:00Z"),
        _event("Pulled", last_timestamp="2026-12-15T12:00:02Z", name=None, uid="uid-1"),
    ]
    reasons = [event["reason"] for event in pod_events(_pod(), events)]
    assert reasons == ["Started", "Pulled", "Scheduled"]


def test_a_late_pod_holds_its_events() -> None:
    events = [
        _event("DeadlineExceeded", event_time="2026-12-15T12:02:01Z"),
        _event("OtherPod", name="branch-gate-abc-shard-2"),
    ]
    finding = late_pod(_pod(STARTED, "2026-12-15T12:02:01Z"), events, _log())
    assert finding is not None
    assert [event["reason"] for event in finding.events] == ["DeadlineExceeded"]
