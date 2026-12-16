"""`devops k8s argo-late-pod-check`: fixtures, the live query, failed reads and the dry run (#9954).

The tests use the `cli` fixture for the command and the `cluster` fixture for the Kubernetes API.
A fixture file and the fake cluster go through the same mapping and the same findings.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.kubernetes import FakeCluster, api_exception, client, event, pod

POD_NAME = "branch-gate-abc-shard-1"
WORKFLOW = "branch-gate-abc"
SUMMARY = "=== 1984 passed in 124.67s ==="
EVENT_MESSAGE = "Pod was active on the node longer than the specified deadline"


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _pod_doc(name: str = POD_NAME, *, finished: datetime, started: datetime) -> dict[str, Any]:
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "namespace": "devops", "uid": f"uid-{name}"},
        "status": {
            "phase": "Succeeded",
            "containerStatuses": [
                {
                    "name": "main",
                    "state": {
                        "terminated": {
                            "exitCode": 0,
                            "startedAt": _stamp(started),
                            "finishedAt": _stamp(finished),
                        }
                    },
                }
            ],
        },
    }


def _event_doc() -> dict[str, Any]:
    return {
        "apiVersion": "v1",
        "kind": "EventList",
        "items": [
            {
                "involvedObject": {"kind": "Pod", "name": POD_NAME, "uid": f"uid-{POD_NAME}"},
                "type": "Warning",
                "reason": "DeadlineExceeded",
                "message": EVENT_MESSAGE,
                "eventTime": "2026-12-15T12:02:01Z",
            }
        ],
    }


def _log(summary_at: datetime) -> str:
    stamp = summary_at.strftime("%Y-%m-%dT%H:%M:%S.000000000Z")
    return (
        f"2026-12-15T12:00:01.000000000Z starting shard\n"
        f"{stamp} {SUMMARY}\n"
        f"2026-12-15T12:02:01.000000000Z done\n"
    )


def _write_fixtures(
    tmp_path: Path, *, delay_seconds: int, summary: bool = True
) -> tuple[Path, Path, Path]:
    finished = datetime(2026, 12, 15, 12, 2, 0, tzinfo=UTC)
    started = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
    summary_at = finished - timedelta(seconds=delay_seconds)
    pod_path = tmp_path / "pod.json"
    pod_path.write_text(json.dumps(_pod_doc(finished=finished, started=started)), encoding="utf-8")
    events_path = tmp_path / "events.json"
    events_path.write_text(json.dumps(_event_doc()), encoding="utf-8")
    log_path = tmp_path / "main.log"
    log_path.write_text(_log(summary_at) if summary else "no summary in this log\n")
    return pod_path, events_path, log_path


def _fixture_args(paths: tuple[Path, Path, Path]) -> list[str]:
    pod_path, events_path, log_path = paths
    return [
        "k8s",
        "argo-late-pod-check",
        "--pod-json",
        str(pod_path),
        "--events-json",
        str(events_path),
        "--log-file",
        str(log_path),
    ]


def _main_status(started: datetime, finished: datetime | None) -> Any:
    if finished is None:
        state = client.V1ContainerState(running=client.V1ContainerStateRunning(started_at=started))
    else:
        state = client.V1ContainerState(
            terminated=client.V1ContainerStateTerminated(
                exit_code=0, started_at=started, finished_at=finished
            )
        )
    return client.V1ContainerStatus(
        name="main",
        image="example.com/runner:1",
        image_id="",
        ready=False,
        restart_count=0,
        started=finished is not None,
        state=state,
    )


def _live_pod(name: str, *, started: datetime, finished: datetime | None) -> Any:
    return pod(
        name,
        "devops",
        phase="Succeeded",
        containers=("main",),
        statuses=[_main_status(started, finished)],
    )


def _calls(core: Any, method: str) -> list[dict[str, Any]]:
    return [kwargs for name, kwargs in core.calls if name == method]


def _live_args() -> list[str]:
    return [
        "k8s",
        "argo-late-pod-check",
        "--namespace",
        "devops",
        "--workflow",
        WORKFLOW,
        "--since",
        "1h",
    ]


def test_late_pod_from_fixture_exits_1_and_prints_times_delay_and_events(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    result = cli(_fixture_args(_write_fixtures(tmp_path, delay_seconds=21)))

    assert result.exit_code == 1
    for text in (
        POD_NAME,
        "2026-12-15T12:00:00Z",
        "2026-12-15T12:02:00Z",
        "2026-12-15T12:01:39Z",
        "21 s",
        "DeadlineExceeded",
        EVENT_MESSAGE,
    ):
        assert text in result.output
    assert cluster.core.calls == []


def test_on_time_pod_from_fixture_exits_0(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    result = cli(_fixture_args(_write_fixtures(tmp_path, delay_seconds=5)))

    assert result.exit_code == 0
    assert POD_NAME not in result.output
    assert "Late pod" not in result.output
    assert cluster.core.calls == []


def test_a_delay_of_exactly_20_s_exits_0(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    result = cli(_fixture_args(_write_fixtures(tmp_path, delay_seconds=20)))

    assert result.exit_code == 0
    assert POD_NAME not in result.output
    assert cluster.core.calls == []


def test_a_fixture_with_no_summary_exits_0(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    result = cli(_fixture_args(_write_fixtures(tmp_path, delay_seconds=21, summary=False)))

    assert result.exit_code == 0
    assert POD_NAME not in result.output


def test_a_one_item_podlist_fixture_is_accepted(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    pod_path, events_path, log_path = _write_fixtures(tmp_path, delay_seconds=21)
    pod_list = {
        "apiVersion": "v1",
        "kind": "PodList",
        "items": [json.loads(pod_path.read_text(encoding="utf-8"))],
    }
    pod_path.write_text(json.dumps(pod_list), encoding="utf-8")

    result = cli(_fixture_args((pod_path, events_path, log_path)))

    assert result.exit_code == 1
    assert POD_NAME in result.output


def test_a_two_pod_podlist_fixture_exits_2(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    pod_path, events_path, log_path = _write_fixtures(tmp_path, delay_seconds=21)
    finished = datetime(2026, 12, 15, 12, 2, 0, tzinfo=UTC)
    started = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
    pod_list = {
        "apiVersion": "v1",
        "kind": "PodList",
        "items": [
            json.loads(pod_path.read_text(encoding="utf-8")),
            _pod_doc("branch-gate-abc-shard-2", finished=finished, started=started),
        ],
    }
    pod_path.write_text(json.dumps(pod_list), encoding="utf-8")

    result = cli(_fixture_args((pod_path, events_path, log_path)))

    assert result.exit_code == 2


def test_pod_json_without_event_json_or_log_file_exits_2(
    cli: Callable[..., Any], tmp_path: Path
) -> None:
    pod_path, _events_path, _log_path = _write_fixtures(tmp_path, delay_seconds=21)
    result = cli(["k8s", "argo-late-pod-check", "--pod-json", str(pod_path)])

    assert result.exit_code == 2


def test_a_non_positive_or_unreadable_since_exits_2(cli: Callable[..., Any]) -> None:
    for value in ("0s", "-1h", "soon"):
        result = cli(
            [
                "k8s",
                "argo-late-pod-check",
                "--namespace",
                "devops",
                "--workflow",
                WORKFLOW,
                "--since",
                value,
            ]
        )
        assert (value, result.exit_code) == (value, 2)


def test_live_query_uses_the_workflow_label_events_and_timestamped_main_logs(
    cli: Callable[..., Any], cluster: FakeCluster
) -> None:
    finished = (datetime.now(UTC) - timedelta(minutes=10)).replace(microsecond=0)
    started = finished - timedelta(minutes=3)
    summary_at = finished - timedelta(seconds=21)
    cluster.core.answers["list_namespaced_pod"] = [
        _live_pod(POD_NAME, started=started, finished=finished),
        # A pod whose main container still runs is ignored.
        _live_pod("branch-gate-abc-running", started=started, finished=None),
    ]
    cluster.core.answers["list_namespaced_event"] = [
        event(
            "DeadlineExceeded",
            kind="Warning",
            message=EVENT_MESSAGE,
            involved_name=POD_NAME,
            event_time=finished,
        )
    ]
    cluster.core.answers["read_namespaced_pod_log"] = {
        ("devops", POD_NAME, "main"): _log(summary_at)
    }

    result = cli(_live_args())

    assert result.exit_code == 1
    pod_calls = _calls(cluster.core, "list_namespaced_pod")
    assert pod_calls[0]["namespace"] == "devops"
    assert pod_calls[0]["label_selector"] == f"workflows.argoproj.io/workflow={WORKFLOW}"
    event_calls = _calls(cluster.core, "list_namespaced_event")
    assert event_calls[0]["namespace"] == "devops"
    log_calls = _calls(cluster.core, "read_namespaced_pod_log")
    assert len(log_calls) == 1
    assert log_calls[0]["name"] == POD_NAME
    assert log_calls[0]["container"] == "main"
    assert log_calls[0]["timestamps"] is True
    for text in (POD_NAME, "21 s", "DeadlineExceeded", EVENT_MESSAGE):
        assert text in result.output


def test_live_query_with_no_late_pod_exits_0(cli: Callable[..., Any], cluster: FakeCluster) -> None:
    finished = (datetime.now(UTC) - timedelta(minutes=10)).replace(microsecond=0)
    started = finished - timedelta(minutes=3)
    cluster.core.answers["list_namespaced_pod"] = [
        _live_pod(POD_NAME, started=started, finished=finished)
    ]
    cluster.core.answers["read_namespaced_pod_log"] = {
        ("devops", POD_NAME, "main"): _log(finished - timedelta(seconds=5))
    }

    result = cli(_live_args())

    assert result.exit_code == 0
    assert "Late pod" not in result.output


def test_a_pod_that_finished_before_the_since_window_is_skipped(
    cli: Callable[..., Any], cluster: FakeCluster
) -> None:
    finished = (datetime.now(UTC) - timedelta(hours=2)).replace(microsecond=0)
    started = finished - timedelta(minutes=3)
    cluster.core.answers["list_namespaced_pod"] = [
        _live_pod(POD_NAME, started=started, finished=finished)
    ]
    cluster.core.answers["read_namespaced_pod_log"] = {
        ("devops", POD_NAME, "main"): _log(finished - timedelta(seconds=21))
    }

    result = cli(_live_args())

    assert result.exit_code == 0
    assert _calls(cluster.core, "read_namespaced_pod_log") == []


@pytest.mark.parametrize(
    "method", ["list_namespaced_pod", "list_namespaced_event", "read_namespaced_pod_log"]
)
def test_a_failed_cluster_read_exits_nonzero_with_the_masked_error_and_no_pass(
    cli: Callable[..., Any], cluster: FakeCluster, method: str
) -> None:
    finished = (datetime.now(UTC) - timedelta(minutes=10)).replace(microsecond=0)
    started = finished - timedelta(minutes=3)
    cluster.core.answers["list_namespaced_pod"] = [
        _live_pod(POD_NAME, started=started, finished=finished)
    ]
    cluster.core.answers["read_namespaced_pod_log"] = {
        ("devops", POD_NAME, "main"): _log(finished - timedelta(seconds=21))
    }
    token = "a" * 40
    cluster.core.fail(method, api_exception(403, "Forbidden", message="token=" + token))

    result = cli(_live_args())

    assert result.exit_code == 1
    assert token not in result.output
    assert "Forbidden" in result.output
    assert "No pod ended" not in result.output


def test_dry_run_prints_the_labelled_pod_list_event_list_and_log_request(
    cli: Callable[..., Any], cluster: FakeCluster
) -> None:
    result = cli([*_live_args(), "--dry-run"])

    assert result.exit_code == 0
    assert cluster.core.calls == []
    assert f"workflows.argoproj.io/workflow={WORKFLOW}" in result.output
    assert "list_namespaced_pod" in result.output
    assert "list_namespaced_event" in result.output
    assert "timestamps=true" in result.output
    assert "container=main" in result.output


def test_fixture_dry_run_plans_no_request(
    cli: Callable[..., Any], cluster: FakeCluster, tmp_path: Path
) -> None:
    result = cli([*_fixture_args(_write_fixtures(tmp_path, delay_seconds=21)), "--dry-run"])

    assert result.exit_code == 0
    assert cluster.core.calls == []
    assert "list_namespaced_pod" not in result.output
    assert "read_namespaced_pod_log" not in result.output
