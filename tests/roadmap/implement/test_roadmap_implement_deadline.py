"""The deadline of a runner Job follows its progress (#3063).

The Kubernetes API is faked at its edge (`FakeCluster`), the wall clock by the `clock` fixture, and
the CronJob template is the committed manifest `k8s/devops/cronjob-runner.yaml`. The log of the
pod is what the fake answers, so a test changes the log to make progress and leaves it to make
none.
"""

from __future__ import annotations

import copy
import logging
import re
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from kubernetes import client
from kubernetes.client.rest import ApiException

from devops_cli.config.env import setting_variables
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    ITEM_LABEL,
    JOB_NAME_LABEL,
    JOB_NAME_LABEL_VALUE,
    RUNNER_TEMPLATE,
    WORKFLOW_POD_SELECTOR_LABEL,
    repository_label,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.implement.implement_deadline import manage_deadlines
from devops_cli.roadmap.run import NO_MODEL_ROWS
from devops_cli.roadmap.stores.store import ImplementRecordKey
from devops_cli.telemetry.tracer import get_tracer, reset_tracer
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.kubernetes import (
    FakeCluster,
    pod,
    running,
    status,
    terminated,
    waiting,
)
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.roadmap_implement import route_pull_status, seed_staged
from tests.support.roadmap_stage import STAGE_REPO, StageRepo

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "app_slug", "openspec_passes"),
    pytest.mark.live("git"),
]

IMPLEMENT_ROW = next(row for row in NO_MODEL_ROWS if row.name == "implement")
JOBS = ("batch", "v1", "jobs")
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
CRONJOBS = ("batch", "v1", "cronjobs")
LABELS = {"implement-repo": repository_label(STAGE_REPO)}
START = datetime(2026, 11, 2, 10, 0, tzinfo=UTC)
NAME = "devops-cli-runner-20261102-100000-ab12"
PROGRESS = "roadmap.devops-cli/progress"
PROGRESS_AT = "roadmap.devops-cli/progress-at"
STALLED = "roadmap.devops-cli/stalled"
UNSCHEDULABLE = "roadmap.devops-cli/unschedulable"
NOT_READY = "roadmap.devops-cli/not-ready"
STALL, EXTENSION, CEILING = 4200, 5400, 14400
TICK = 450  # a round of the row, in seconds: 7 minutes and a tick of the Service, rounded


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [cronjob_template(RUNNER_TEMPLATE)]
    cluster.core.answers["list_namespaced_pod"] = [pod(f"{NAME}-x1", namespace="devops")]
    cluster.core.answers["read_namespaced_pod_log"] = ""
    return cluster


@pytest.fixture
def now(clock: ClockFake) -> ClockFake:
    """The wall clock at `START`, the start of the Job."""
    clock.move_to(START)
    return clock


@pytest.fixture
def spans(monkeypatch: pytest.MonkeyPatch, config: Callable[..., Any]) -> Iterator[list[Any]]:
    """Every OTLP payload that the tracer sends."""
    from devops_cli.telemetry.exporter import OtlpSignal
    from tests.support.fakes.otlp import decode_export

    config(telemetry={"enabled": True})
    reset_tracer()
    payloads: list[Any] = []
    monkeypatch.setattr(
        get_tracer(),
        "export_encoded",
        lambda sig, body, ct: (payloads.append(decode_export(OtlpSignal(sig), body, ct)), True)[1],
    )
    yield payloads
    reset_tracer()


def _deadline_spans(payloads: list[Any]) -> list[dict[str, Any]]:
    get_tracer().flush()
    found = [
        span
        for payload in payloads
        for resource in payload.get("resourceSpans", [])
        for scope in resource.get("scopeSpans", [])
        for span in scope.get("spans", [])
        if span.get("name") == "implement.deadline"
    ]
    return [
        {
            attr["key"]: next(iter(attr["value"].values()))
            for attr in span.get("attributes", [])
            if attr["key"].split(".")[0] in {"job", "deadline", "reason"}
        }
        for span in found
    ]


def _seed(
    kube: FakeCluster,
    *,
    deadline: int = EXTENSION,
    annotations: dict[str, str] | None = None,
    started: datetime | None = START,
    name: str = NAME,
) -> None:
    """A running Job of the repository, as the Job controller and the Service left it."""
    job: dict[str, Any] = {
        "metadata": {
            "name": name,
            "namespace": "devops",
            "labels": dict(LABELS),
            "annotations": {PROGRESS_AT: str(int(START.timestamp()))}
            if annotations is None
            else annotations,
        },
        "spec": {"activeDeadlineSeconds": deadline},
        "status": {"startTime": started.strftime("%Y-%m-%dT%H:%M:%SZ")} if started else {},
    }
    kube.custom_objects.objects[JOBS] = [job]


def _job(kube: FakeCluster) -> dict[str, Any]:
    (job,) = kube.custom_objects.objects[JOBS]
    return job


def _deadline(kube: FakeCluster) -> int:
    deadline: int = _job(kube)["spec"]["activeDeadlineSeconds"]
    return deadline


def _patches(kube: FakeCluster) -> list[dict[str, Any]]:
    return [
        call[1]["body"]
        for call in kube.custom_objects.calls
        if call[0] == "patch_namespaced_custom_object"
    ]


def _manage() -> None:
    api = ClusterJobs()
    manage_deadlines(api, api.list_jobs(LABELS))


def _log(kube: FakeCluster, text: str) -> None:
    kube.core.answers["read_namespaced_pod_log"] = text


# ── The extension ───────────────────────────────────────────────────────────────────────────


def test_a_changed_log_sets_the_deadline_to_the_time_since_the_start_plus_the_extension(
    kube: FakeCluster, now: ClockFake
) -> None:
    _seed(kube)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(1800)

    _manage()

    assert (_deadline(kube), _job(kube)["metadata"]["annotations"][PROGRESS_AT]) == (
        1800 + EXTENSION,
        str(int((START + timedelta(seconds=1800)).timestamp())),
    )


def test_a_changed_log_of_the_agent_container_extends_the_deadline_of_a_job_on_the_phases(
    kube: FakeCluster, now: ClockFake
) -> None:
    """On the phases (#3700), the deadline reads the container that runs: `agent`, after
    `prepare` ended (#6690)."""
    _seed(kube)
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            f"{NAME}-x1",
            namespace="devops",
            init_containers=("prepare", "agent"),
            containers=("publish",),
            init_statuses=[status("prepare", terminated(0)), status("agent", running())],
            statuses=[status("publish", waiting("PodInitializing"))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = {
        ("devops", f"{NAME}-x1", "agent"): "Tool call: read_file, ok.\n"
    }
    now.shift(1800)

    _manage()

    reads = [c[1].get("container") for c in kube.core.calls if c[0] == "read_namespaced_pod_log"]
    assert (_deadline(kube), reads) == (1800 + EXTENSION, ["agent"])


def test_the_log_is_read_for_the_lines_of_the_constant_and_its_digest_is_kept(
    kube: FakeCluster, now: ClockFake
) -> None:
    _seed(kube)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(60)

    _manage()

    (call,) = [c for c in kube.core.calls if c[0] == "read_namespaced_pod_log"]
    first = _job(kube)["metadata"]["annotations"][PROGRESS]
    _log(kube, "Tool call: read_file, ok.\nTool call: edit_file, ok.\n")
    now.shift(60)
    _manage()
    assert (
        call[1]["tail_lines"],
        len(first),
        first != _job(kube)["metadata"]["annotations"][PROGRESS],
    ) == (
        20,
        64,
        True,
    )


def test_a_progress_event_never_lowers_the_deadline(kube: FakeCluster, now: ClockFake) -> None:
    _seed(kube, deadline=9000)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(600)

    _manage()

    assert (_deadline(kube), _job(kube)["metadata"]["annotations"][PROGRESS] != "") == (9000, True)


def test_the_deadline_stops_at_the_ceiling(kube: FakeCluster, now: ClockFake) -> None:
    _seed(kube, deadline=CEILING - 100)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(CEILING - 600)

    _manage()

    assert _deadline(kube) == CEILING


def test_a_job_at_the_ceiling_keeps_its_deadline_on_progress(
    kube: FakeCluster, now: ClockFake, spans: list[Any]
) -> None:
    _seed(kube, deadline=CEILING)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(CEILING - 600)

    _manage()

    assert (_deadline(kube), _deadline_spans(spans)) == (CEILING, [])


def test_a_job_without_the_annotation_of_the_service_keeps_its_deadline(
    kube: FakeCluster, now: ClockFake
) -> None:
    _seed(kube, deadline=7200, annotations={})
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(7000)

    _manage()

    assert (_deadline(kube), _patches(kube)) == (7200, [])


def test_a_job_whose_pod_has_not_started_is_left_alone(kube: FakeCluster, now: ClockFake) -> None:
    _seed(kube, started=None)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(600)

    _manage()

    assert _patches(kube) == []


def test_a_job_that_ended_is_left_alone(kube: FakeCluster, now: ClockFake) -> None:
    _seed(kube)
    _job(kube)["status"]["conditions"] = [{"type": "Failed", "status": "True"}]
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(600)

    _manage()

    assert _patches(kube) == []


def test_a_log_that_the_api_refuses_is_no_progress_and_raises_nothing(
    kube: FakeCluster, now: ClockFake
) -> None:
    _seed(kube)
    _log(kube, "")
    kube.core.answers["read_namespaced_pod_log"] = ApiException(status=400, reason="Bad Request")
    now.shift(600)

    _manage()

    assert (_patches(kube), _deadline(kube)) == ([], EXTENSION)


# ── The stall ───────────────────────────────────────────────────────────────────────────────


def test_a_log_that_stays_the_same_for_the_stall_time_ends_the_job_by_its_deadline(
    kube: FakeCluster, now: ClockFake
) -> None:
    _seed(kube, annotations={PROGRESS_AT: str(int(START.timestamp())), PROGRESS: ""})
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(60)
    _manage()
    saw = _job(kube)["metadata"]["annotations"][PROGRESS_AT]
    now.shift(STALL)

    _manage()

    annotations = _job(kube)["metadata"]["annotations"]
    assert (
        _deadline(kube),
        annotations[STALLED],
        saw != str(int(START.timestamp())),
    ) == (60 + STALL, str(STALL), True)


def test_a_silence_below_the_stall_time_changes_no_deadline(
    kube: FakeCluster, now: ClockFake
) -> None:
    _seed(kube)
    now.shift(STALL - 1)

    _manage()

    assert (_patches(kube), _deadline(kube)) == ([], EXTENSION)


def test_an_empty_log_is_no_progress(kube: FakeCluster, now: ClockFake) -> None:
    _seed(kube)
    _log(kube, "")
    now.shift(600)

    _manage()

    assert _patches(kube) == []


def test_a_stalled_job_is_marked_one_time(kube: FakeCluster, now: ClockFake) -> None:
    _seed(kube)
    now.shift(STALL)
    _manage()
    now.shift(TICK)

    _manage()

    assert len(_patches(kube)) == 1


# ── A replay ────────────────────────────────────────────────────────────────────────────────


def _replay(kube: FakeCluster, now: ClockFake, *, progress: bool, hours: int) -> tuple[int, int]:
    """Run a round every `TICK` seconds, as the Job controller would end the Job at its deadline.
    Return the deadline at which the Job ended (0 when it did not) and the most seconds that its
    deadline was ahead of the clock."""
    _seed(kube)
    steps = hours * 3600 // TICK
    ahead = 0
    for step in range(1, steps + 1):
        now.shift(TICK)
        if progress:
            _log(kube, f"Tool call: read_file, ok. {step}\n")
        elapsed = step * TICK
        if elapsed >= _deadline(kube):
            return _deadline(kube), ahead
        _manage()
        ahead = max(ahead, _deadline(kube) - elapsed)
    return 0, ahead


def test_a_replay_of_three_hours_that_makes_progress_finishes_without_a_deadline(
    kube: FakeCluster, now: ClockFake
) -> None:
    ended, ahead = _replay(kube, now, progress=True, hours=3)

    assert (ended, _deadline(kube) <= CEILING, ahead >= EXTENSION - TICK) == (0, True, True)


def test_a_replay_that_makes_progress_ends_at_the_ceiling(
    kube: FakeCluster, now: ClockFake
) -> None:
    ended, _ = _replay(kube, now, progress=True, hours=5)

    assert (ended, _deadline(kube)) == (CEILING, CEILING)


def test_a_replay_that_makes_none_ends_at_the_stall_time(kube: FakeCluster, now: ClockFake) -> None:
    ended, _ = _replay(kube, now, progress=False, hours=3)

    stalled = int(_job(kube)["metadata"]["annotations"][STALLED])
    assert (STALL <= ended <= STALL + TICK, STALL <= stalled <= STALL + TICK) == (True, True)


# ── The trace ───────────────────────────────────────────────────────────────────────────────


def test_an_extension_is_a_span_with_the_old_and_the_new_deadline_and_the_reason(
    kube: FakeCluster, now: ClockFake, spans: list[Any]
) -> None:
    _seed(kube)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(1800)

    _manage()
    get_tracer().flush()

    assert _deadline_spans(spans) == [
        {
            "job": NAME,
            "deadline.previous_seconds": str(EXTENSION),
            "deadline.seconds": str(1800 + EXTENSION),
            "reason": "progress",
        }
    ]


def test_a_deadline_cut_to_the_ceiling_says_so(
    kube: FakeCluster, now: ClockFake, spans: list[Any]
) -> None:
    _seed(kube, deadline=CEILING - 100)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(CEILING - 600)

    _manage()
    get_tracer().flush()

    (span,) = _deadline_spans(spans)
    assert (span["deadline.seconds"], span["reason"]) == (str(CEILING), "progress, ceiling")


def test_a_stall_is_a_span_with_the_reason_stall(
    kube: FakeCluster, now: ClockFake, spans: list[Any]
) -> None:
    _seed(kube)
    now.shift(STALL)

    _manage()
    get_tracer().flush()

    (span,) = _deadline_spans(spans)
    assert (span["deadline.seconds"], span["reason"]) == (str(STALL), "stall")


def test_a_round_with_no_change_of_the_deadline_makes_no_span(
    kube: FakeCluster, now: ClockFake, spans: list[Any]
) -> None:
    _seed(kube)
    now.shift(60)

    _manage()
    get_tracer().flush()

    assert _deadline_spans(spans) == []


# ── The round ───────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def api(github_api: GitHubApiFake) -> GitHubApiFake:
    route_pull_status(github_api)
    return github_api


def _round(store: InMemoryRoadmapStore, repo: StageRepo) -> None:
    IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=repo.clone)


def _created(kube: FakeCluster) -> dict[str, Any]:
    (workflow,) = kube.custom_objects.objects[WORKFLOWS]
    return workflow


def _running_workflow_status(started: datetime) -> dict[str, Any]:
    stamp = started.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "phase": "Running",
        "startedAt": stamp,
        "nodes": {
            "step-agent": {
                "type": "Pod",
                "phase": "Running",
                "startedAt": stamp,
            }
        },
    }


def test_a_round_creates_the_workflow_with_the_progress_annotation(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    seed_staged(store)

    _round(store, staged_repo)

    workflow = _created(kube)
    annotation = (PROGRESS_AT, workflow["metadata"]["annotations"][PROGRESS_AT])
    assert (
        workflow["spec"]["workflowTemplateRef"],
        annotation[0],
        int(START.timestamp()) <= int(annotation[1]) <= int(datetime.now(UTC).timestamp()),
        kube.custom_objects.objects.get(JOBS, []),
    ) == ({"name": "roadmap-implement"}, PROGRESS_AT, True, [])


def test_a_later_round_extends_the_deadline_of_the_workflow_it_created(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    started = datetime.now(UTC).replace(microsecond=0)
    _created(kube)["status"] = _running_workflow_status(started)
    _log(kube, "Tool call: read_file, ok.\n")
    now.shift(900)

    _round(store, staged_repo)

    wf = _created(kube)
    seen = int(wf["metadata"]["annotations"][PROGRESS_AT])
    assert wf["metadata"]["annotations"][PROGRESS]
    assert (
        0
        <= wf["spec"]["activeDeadlineSeconds"] - EXTENSION - (seen - int(started.timestamp()))
        <= 1
    )
    assert wf["spec"]["activeDeadlineSeconds"] <= CEILING


@pytest.mark.usefixtures("no_continuation")
def test_the_report_of_a_stalled_workflow_patches_shutdown_and_names_the_silence(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    _created(kube)["status"] = _running_workflow_status(START)
    now.shift(STALL)
    _round(store, staged_repo)
    assert _created(kube)["spec"]["shutdown"] == "Terminate"
    assert _created(kube)["metadata"]["annotations"][STALLED] == str(STALL)
    _created(kube)["status"]["phase"] = "Failed"

    _round(store, staged_repo)

    (comment,) = [
        c.body for c in store.comments_on(number) if "roadmap implement" in c.body.splitlines()[0]
    ]
    held = store.item(number)
    assert held is not None
    assert (
        MESSAGES.roadmap.implement_job_report_stalled.format(seconds=STALL).strip() in comment,
        held.job_record.get(ImplementRecordKey.FAILURE),
    ) == (True, "timeout")


@pytest.mark.usefixtures("no_continuation")
def test_the_report_of_an_unschedulable_workflow_names_the_class_unschedulable(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    """A pod that the scheduler never placed is no timeout of the code: it gets its own class
    (#10639)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    _pending_pod(kube, _unschedulable_pod(START))
    now.shift(11 * 60)
    _round(store, staged_repo)
    _created(kube)["status"]["phase"] = "Failed"

    _round(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert held.job_record.get(ImplementRecordKey.FAILURE) == "unschedulable"


def _pending_pod_status(started: datetime) -> dict[str, Any]:
    """The status of a Workflow whose step pod started at `started` and stays `Pending`."""
    held = _running_workflow_status(started)
    held["nodes"]["step-agent"]["phase"] = "Pending"
    return held


def test_the_report_of_a_stalled_workflow_with_a_pending_pod(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    """A `Pending` step pod writes no log, so the stall ends its Workflow (#10051)."""
    seed_staged(store)
    _round(store, staged_repo)
    _created(kube)["status"] = _pending_pod_status(START)
    _log(kube, "")
    now.shift(STALL)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (wf["spec"].get("shutdown"), wf["metadata"]["annotations"].get(STALLED)) == (
        "Terminate",
        str(STALL),
    )


def test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    """The wait for the item mutex is no silence of a pod: the clock of the stall starts again
    with the newest pod node (#10051)."""
    seed_staged(store)
    _round(store, staged_repo)
    _created(kube)["status"] = {
        "phase": "Running",
        "startedAt": START.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "nodes": {},
    }
    now.shift(STALL + 600)
    _round(store, staged_repo)
    _created(kube)["status"] = _pending_pod_status(START + timedelta(seconds=STALL + 600))
    _log(kube, "")
    _round(store, staged_repo)
    assert "shutdown" not in _created(kube)["spec"]
    now.shift(STALL)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (wf["spec"].get("shutdown"), wf["metadata"]["annotations"].get(STALLED)) == (
        "Terminate",
        str(STALL),
    )


def _unschedulable_pod(since: datetime) -> Any:
    """A `Pending` pod that the scheduler cannot place, since `since` (#10615)."""
    held = pod(f"{NAME}-agent", namespace="devops", phase="Pending")
    held.status.conditions = [
        client.V1PodCondition(
            type="PodScheduled",
            status="False",
            reason="Unschedulable",
            last_transition_time=since,
        )
    ]
    return held


def _not_ready_pod(since: datetime, **kwargs: Any) -> Any:
    """A placed pod that has not been ready since `since` (#10926)."""
    held = pod(f"{NAME}-agent", namespace="devops", phase="Pending", **kwargs)
    held.status.conditions = [
        client.V1PodCondition(type="PodScheduled", status="True", last_transition_time=since),
        client.V1PodCondition(type="Initialized", status="False", last_transition_time=since),
        client.V1PodCondition(type="Ready", status="False", last_transition_time=since),
    ]
    return held


def _pending_pod(kube: FakeCluster, held: Any) -> None:
    """Make `held` the pod of the Workflow, which waits in its `Pending` pod node."""
    _created(kube)["status"] = _pending_pod_status(START)
    kube.core.answers["list_namespaced_pod"] = [held]
    _log(kube, "")


@pytest.mark.parametrize(("minutes", "stops"), [(8, True), (6, False)])
def test_an_unschedulable_pod_ends_its_workflow_after_seven_minutes(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    minutes: int,
    stops: bool,
) -> None:
    """The Workflow ends at once, so its lane slot is free, and the stall mark makes the report
    count the run as one that a new attempt can fix (#10615)."""
    seed_staged(store)
    _round(store, staged_repo)
    _pending_pod(kube, _unschedulable_pod(START))
    now.shift(minutes * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (
        wf["spec"].get("shutdown"),
        STALLED in wf["metadata"]["annotations"],
        UNSCHEDULABLE in wf["metadata"]["annotations"],
        NOT_READY in wf["metadata"]["annotations"],
    ) == (("Terminate" if stops else None), stops, stops, False)


@pytest.mark.parametrize(("minutes", "stops"), [(8, True), (6, False)])
def test_a_pod_that_never_becomes_ready_ends_its_workflow_after_seven_minutes(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    minutes: int,
    stops: bool,
) -> None:
    """A pod that never becomes ready ends as an unschedulable pod does, and the mark names the
    containers that were not ready (#10926)."""
    seed_staged(store)
    _round(store, staged_repo)
    held = _not_ready_pod(START)
    held.status.container_statuses = [status("main", waiting("PodInitializing"))]
    _pending_pod(kube, held)
    now.shift(minutes * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (
        wf["spec"].get("shutdown"),
        STALLED in wf["metadata"]["annotations"],
        wf["metadata"]["annotations"].get(NOT_READY),
    ) == (("Terminate" if stops else None), stops, ("main:PodInitializing" if stops else None))


def _says(template: str, line: str) -> bool:
    """Whether log `line` is `template` with a value in each of its placeholders."""
    pattern = r".+".join(re.escape(part) for part in re.split(r"\{\w+\}", template))
    return re.fullmatch(pattern, line) is not None


@pytest.mark.parametrize(
    ("held", "expected", "other"),
    [
        (_unschedulable_pod(START), "unschedulable", "not ready"),
        (_not_ready_pod(START), "not ready", "unschedulable"),
    ],
)
def test_the_log_line_of_an_ended_workflow_names_its_own_case(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    caplog: pytest.LogCaptureFixture,
    held: Any,
    expected: str,
    other: str,
) -> None:
    """A Workflow that the Service ends for a pod that is not ready gets the log text of that rule,
    and an unschedulable Workflow keeps the log text of its own rule (#10926)."""
    seed_staged(store)
    _round(store, staged_repo)
    _pending_pod(kube, held)
    now.shift(8 * 60)
    module = "devops_cli.roadmap.implement.implement_deadline"
    caplog.set_level(logging.INFO, logger=module)

    _round(store, staged_repo)

    texts = MESSAGES.roadmap
    templates = {
        "unschedulable": texts.implement_deadline_unschedulable,
        "not ready": texts.implement_deadline_not_ready,
    }
    lines = [r.getMessage() for r in caplog.records if r.name == module]
    assert (
        any(_says(templates[expected], line) for line in lines),
        any(_says(templates[other], line) for line in lines),
    ) == (True, False)


def test_a_pod_whose_sidecar_never_becomes_ready_is_marked_not_ready(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    held = _not_ready_pod(
        START,
        init_containers=("gateway-proxy",),
        sidecars=("gateway-proxy",),
        containers=("main",),
    )
    held.status.init_container_statuses = [status("gateway-proxy", waiting("CrashLoopBackOff"))]
    held.status.container_statuses = [status("main", waiting("PodInitializing"))]
    _pending_pod(kube, held)
    now.shift(8 * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert wf["metadata"]["annotations"].get(NOT_READY) == (
        "gateway-proxy:CrashLoopBackOff,main:PodInitializing"
    )
    assert UNSCHEDULABLE not in wf["metadata"]["annotations"]


def test_a_pod_not_ready_for_less_than_the_limit_keeps_running(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    _pending_pod(kube, _not_ready_pod(START))
    now.shift(6 * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert "shutdown" not in wf["spec"]
    assert NOT_READY not in wf["metadata"]["annotations"]


def test_a_ready_pod_is_not_ended_by_the_not_ready_rule(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    held = pod(f"{NAME}-agent", namespace="devops", phase="Running")
    held.status.conditions = [
        client.V1PodCondition(type="PodScheduled", status="True", last_transition_time=START),
        client.V1PodCondition(type="Initialized", status="True", last_transition_time=START),
        client.V1PodCondition(type="Ready", status="True", last_transition_time=START),
    ]
    _pending_pod(kube, held)
    now.shift(8 * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert "shutdown" not in wf["spec"]
    assert NOT_READY not in wf["metadata"]["annotations"]


def test_an_ended_pod_is_not_counted_by_the_not_ready_rule(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    held = pod(f"{NAME}-agent", namespace="devops", phase="Failed")
    held.status.conditions = [
        client.V1PodCondition(type="PodScheduled", status="True", last_transition_time=START),
        client.V1PodCondition(type="Initialized", status="True", last_transition_time=START),
        client.V1PodCondition(type="Ready", status="False", last_transition_time=START),
    ]
    _pending_pod(kube, held)
    now.shift(8 * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert "shutdown" not in wf["spec"]
    assert NOT_READY not in wf["metadata"]["annotations"]


def _placed_pod(component: str, *, node: str, phase: str = "Running") -> Any:
    """A pod of a roadmap job that the scheduler placed on `node`."""
    held = pod(f"{component}-pod", namespace="devops", phase=phase, node_name=node)
    held.metadata.labels = {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE, COMPONENT_LABEL: component}
    return held


def _agent_waits_beside(
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    others: list[Any],
    waiting_pod: Any | None = None,
) -> None:
    """The `prepare` pod of the Workflow bound its volume to `node-a`, and its `agent` pod has been
    unschedulable since `START`, or is `waiting_pod`. `others` are the pods of the other roadmap
    jobs. The answer follows the label selector, as the answer of the API does."""
    waiting_pod = waiting_pod if waiting_pod is not None else _unschedulable_pod(START)
    _pending_pod(kube, waiting_pod)
    prepare = _placed_pod("roadmap-implement", node="node-a", phase="Succeeded")
    waiting_pod.metadata.labels = dict(prepare.metadata.labels)
    for own in (prepare, waiting_pod):
        own.metadata.labels[WORKFLOW_POD_SELECTOR_LABEL] = _created(kube)["metadata"]["name"]

    def _selected(namespace: str, *, label_selector: str, **_: Any) -> Any:
        key, _equals, value = label_selector.partition("=")
        pods = (prepare, waiting_pod, *others)
        return SimpleNamespace(items=[p for p in pods if p.metadata.labels.get(key) == value])

    monkeypatch.setattr(kube.core, "list_namespaced_pod", _selected)


@pytest.mark.parametrize(
    "component", ["roadmap-fix-checks", "roadmap-stage", "roadmap-implement", "roadmap-infra-apply"]
)
def test_a_wait_for_the_memory_of_another_roadmap_job_keeps_the_workflow(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    component: str,
) -> None:
    """The node of the volume holds a live pod of another job, so the wait ends with that pod. The
    Workflow does not end after 10 minutes, so the wait uses no continuation (#11248)."""
    seed_staged(store)
    _round(store, staged_repo)
    _agent_waits_beside(kube, monkeypatch, [_placed_pod(component, node="node-a")])
    now.shift(STALL - 1)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (wf["spec"].get("shutdown"), STALLED in wf["metadata"]["annotations"]) == (None, False)


@pytest.mark.parametrize(("minutes", "stops"), [(6, False), (8, True)])
def test_the_seven_minutes_count_from_the_end_of_the_wait_for_another_roadmap_job(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    minutes: int,
    stops: bool,
) -> None:
    """The scheduler needs a moment to place the pod after the other pod ended. A round in that
    moment does not end the Workflow for the time that it waited before (#11248)."""
    seed_staged(store)
    _round(store, staged_repo)
    others = [_placed_pod("roadmap-fix-checks", node="node-a")]
    _agent_waits_beside(kube, monkeypatch, others)
    now.shift(30 * 60)
    _round(store, staged_repo)
    others.clear()
    now.shift(minutes * 60)

    _round(store, staged_repo)

    assert _created(kube)["spec"].get("shutdown") == ("Terminate" if stops else None)


@pytest.mark.parametrize(
    "other",
    [
        _placed_pod("roadmap-stage", node="node-b"),
        _placed_pod("roadmap-stage", node="node-a", phase="Succeeded"),
        _placed_pod("roadmap-review", node="node-a"),
    ],
    ids=["another-node", "ended", "small-job"],
)
def test_a_pod_that_no_roadmap_job_holds_back_ends_its_workflow(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    other: Any,
) -> None:
    """No live pod of a stage, implement or fix-checks job is on the node of the volume, so the end
    of such a job does not give the pod its memory (#11248)."""
    seed_staged(store)
    _round(store, staged_repo)
    _agent_waits_beside(kube, monkeypatch, [other])
    now.shift(11 * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (wf["spec"].get("shutdown"), UNSCHEDULABLE in wf["metadata"]["annotations"]) == (
        "Terminate",
        True,
    )


def test_a_pod_that_can_never_start_ends_while_other_roadmap_jobs_run_on_its_node(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The node is too small for the pod, and a pod of another job is on it in each round. The wait
    counts as progress only up to the stall time, so the Workflow does not hold its lane for good
    (#11248)."""
    seed_staged(store)
    _round(store, staged_repo)
    _agent_waits_beside(kube, monkeypatch, [_placed_pod("roadmap-stage", node="node-a")])
    jobs = ClusterJobs()
    waited = 0

    while "shutdown" not in _created(kube)["spec"] and waited < CEILING:
        now.shift(TICK)
        waited += TICK
        manage_deadlines(jobs, jobs.list_workflows(LABELS))

    assert STALL < waited <= STALL + 600 + 2 * TICK
    assert UNSCHEDULABLE in _created(kube)["metadata"]["annotations"]


def test_a_pod_not_ready_beside_another_roadmap_job_ends_its_workflow(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pod that the scheduler placed and whose container fails ends at the not-ready limit. The
    wait for the memory of another job applies only to an unschedulable pod (#10926)."""
    seed_staged(store)
    _round(store, staged_repo)
    held = _not_ready_pod(START)
    held.status.container_statuses = [status("main", waiting("CrashLoopBackOff"))]
    _agent_waits_beside(kube, monkeypatch, [_placed_pod("roadmap-stage", node="node-a")], held)
    now.shift(8 * 60)

    _round(store, staged_repo)

    wf = _created(kube)
    assert (wf["spec"].get("shutdown"), wf["metadata"]["annotations"].get(NOT_READY)) == (
        "Terminate",
        "main:CrashLoopBackOff",
    )


def test_a_refused_patch_of_one_workflow_does_not_stop_the_round_for_the_others(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The API refuses the patch that ends the first Workflow, as an admission policy does. The
    round ends the second one and does not fail, because a row that fails its limit of rounds
    stops for each item of the repository. The warning names the item that failed (#11248)."""
    seed_staged(store)
    _round(store, staged_repo)
    _pending_pod(kube, _unschedulable_pod(START))
    refused = _created(kube)
    other = copy.deepcopy(refused)
    other["metadata"]["name"] = "devops-cli-implement-other"
    other["metadata"]["labels"][ITEM_LABEL] = "99"
    kube.custom_objects.objects[WORKFLOWS].append(other)
    patch = kube.custom_objects.patch_namespaced_custom_object

    def _refuse_the_first(*args: Any, **kwargs: Any) -> Any:
        if refused["metadata"]["name"] in args:
            raise ApiException(status=403, reason="Forbidden")
        return patch(*args, **kwargs)

    monkeypatch.setattr(kube.custom_objects, "patch_namespaced_custom_object", _refuse_the_first)
    now.shift(11 * 60)

    _round(store, staged_repo)

    held = kube.custom_objects.objects[WORKFLOWS]
    (warning,) = [record.getMessage() for record in caplog.records if record.levelname == "WARNING"]
    assert [workflow["spec"].get("shutdown") for workflow in held] == [None, "Terminate"]
    assert all(
        text in warning
        for text in (
            f"#{refused['metadata']['labels'][ITEM_LABEL]}",
            held[0]["metadata"]["name"],
            "403",
        )
    )


def test_queued_implement_workflow_waiting_for_mutex_is_not_stalled(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    """Requirement: Queued Workflow without a pod node stays (#3105, #10051)."""
    seed_staged(store)
    _round(store, staged_repo)
    _created(kube)["status"] = {
        "phase": "Running",
        "startedAt": START.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "nodes": {},
        "synchronization": {"mutex": {"waiting": [{"holder": "other-wf"}]}},
    }
    now.shift(STALL + 600)

    _round(store, staged_repo)

    wf = _created(kube)
    assert STALLED not in wf["metadata"]["annotations"]
    assert "shutdown" not in wf["spec"]
    assert "activeDeadlineSeconds" not in wf["spec"]
    assert not any(job.has_pod for job in ClusterJobs().list_workflows(LABELS))


@pytest.mark.usefixtures("no_continuation")
def test_the_report_of_a_workflow_that_did_not_stall_does_not_mention_a_stall(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    now: ClockFake,
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    _created(kube)["status"] = {"phase": "Failed"}

    _round(store, staged_repo)

    (comment,) = [
        c.body for c in store.comments_on(number) if "roadmap implement" in c.body.splitlines()[0]
    ]
    assert "stall" not in comment.lower()


def test_the_variables_of_the_settings_are_the_ones_of_the_deployment() -> None:
    assert (
        setting_variables()["roadmap.implement.deadline_extension_seconds"]
        == "DEVOPS_CLI_ROADMAP_IMPLEMENT_DEADLINE_EXTENSION_SECONDS"
    )
