"""The record of each Service Job run in `valkey-roadmap` (#4589): the launch seam writes the
start, and the reconcile step of the Service writes the end.

The Jobs are on the fake cluster, and the store is the in-memory Valkey."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeServer, FakeValkey

from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job_api import ClusterJobs, _workflow_counts_output
from devops_cli.roadmap.implement.implement_size import runner_size
from devops_cli.roadmap.job_launcher import RunnerUnit, launch
from devops_cli.roadmap.run import NO_MODEL_ROWS
from devops_cli.roadmap.run_record import reconcile_runs
from devops_cli.valkey.cache import ValkeyCacheTier, install_roadmap_state_tier
from tests.support.fakes.cluster_jobs import CRONJOBS, JOBS, runner_cronjob_manifest
from tests.support.fakes.kubernetes import FakeCluster, client, pod, status
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

REPO = "owner/name"
RECORD = "roadmap:v1:run:owner/name:8f3c"
# Each index and the member of run 8f3c in it: `runs:all` also names the repository, so that a read
# of all repositories finds the record.
MEMBERS = {
    "roadmap:v1:runs:owner/name": "8f3c",
    "roadmap:v1:runs:owner/name:item-42": "8f3c",
    "roadmap:v1:runs:all": "owner/name:8f3c",
}
INDEXES = tuple(MEMBERS)
TTL = 2_592_000
JOB = "devops-cli-fix-checks-42"
ENDED = "2026-12-16T12:00:00+00:00"
COUNTS = {
    "requests": 12,
    "input_tokens": 3400,
    "output_tokens": 560,
    "tool_calls": 7,
    "stop_reason": "repaired",
    "limit": "",
}


@pytest.fixture
def jobs(cluster: FakeCluster) -> FakeCluster:
    """The fake cluster with CronJob devops-cli-runner; each created Job gets the next uid."""
    cluster.custom_objects.objects[CRONJOBS] = [runner_cronjob_manifest()]
    cluster.custom_objects.next_uids = ["8f3c", "9a1d"]
    return cluster


@pytest.fixture
def store(roadmap_state_valkey: ValkeyCacheTier, valkey_server: FakeServer) -> FakeValkey:
    """The `valkey-roadmap` of the run records, as a second client reads it."""
    return FakeValkey(server=valkey_server, decode_responses=True)


def _launch(name: str = JOB, item: int | None = 42, repo: str = REPO) -> str:
    unit = RunnerUnit(
        row=ServiceRow.FIX_CHECKS,
        repo=RepoRef(repo),
        item=item,
        args=("roadmap", "fix-checks"),
        size=runner_size(ServiceRow.FIX_CHECKS),
        name=name,
        deadline=3600,
    )
    return launch(ClusterJobs(), unit)


def _job(cluster: FakeCluster, name: str = JOB) -> dict[str, Any]:
    return next(j for j in cluster.custom_objects.objects[JOBS] if j["metadata"]["name"] == name)


def _finish(cluster: FakeCluster, condition: str, message: str | None) -> None:
    """End the Job with `condition`, with one pod whose container ended with `message`."""
    _job(cluster)["status"] = {
        "conditions": [{"type": condition, "status": "True", "lastTransitionTime": ENDED}]
    }
    ended = client.V1ContainerState(
        terminated=client.V1ContainerStateTerminated(exit_code=0, message=message)
    )
    cluster.core.answers["list_namespaced_pod"] = [
        pod(f"{JOB}-x", "devops", containers=("publish",), statuses=[status("publish", ended)])
    ]


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING and record.name == "devops_cli.roadmap.run_record"
    ]


def test_launch_writes_the_start_record_and_its_three_indexes(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    before = datetime.now(UTC)

    _launch()

    record = store.hgetall(RECORD)
    started = datetime.fromisoformat(record.pop("started_at"))
    assert before <= started <= datetime.now(UTC)
    assert record == {
        "run_id": "8f3c",
        "repo": REPO,
        "job": JOB,
        "row": "fix-checks",
        "item": "42",
        "deadline_seconds": "3600",
    }
    assert [store.zscore(index, member) for index, member in MEMBERS.items()] == [
        started.timestamp()
    ] * 3
    assert [store.ttl(key) for key in (RECORD, *INDEXES)] == [TTL] * 4


def test_a_write_removes_the_index_members_older_than_30_days(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    old = (datetime.now(UTC) - timedelta(days=31)).timestamp()
    for index in INDEXES:
        store.zadd(index, {"gone-long-ago": old})

    _launch()

    assert [store.zrange(index, 0, -1) for index in INDEXES] == [[m] for m in MEMBERS.values()]


@pytest.mark.parametrize("item", [None, 0])
def test_a_run_with_no_item_has_no_item_and_no_item_index(
    jobs: FakeCluster, store: FakeValkey, item: int | None
) -> None:
    """`docs-audit` gives the item 0 for a run of no item."""
    _launch(item=item)

    assert "item" not in store.hgetall(RECORD)
    assert sorted(store.keys("roadmap:v1:runs:*")) == [
        "roadmap:v1:runs:all",
        "roadmap:v1:runs:owner/name",
    ]


@pytest.mark.parametrize(("served", "ended"), [(False, ENDED), (True, None)])
def test_a_row_also_reconciles_each_repository_that_has_no_row_of_its_own(
    jobs: FakeCluster,
    store: FakeValkey,
    config: Callable[..., Path],
    served: bool,
    ended: str | None,
) -> None:
    """A repository of `infra.repos` alone, or one that left `service.repos`, gets Jobs and has no
    recover row. The row of a served repository leaves another served one to its own row."""
    config({"service": {"repos": [REPO, *(["owner/infra"] if served else [])]}})
    _launch(repo="owner/infra")
    _finish(jobs, "Complete", None)

    reconcile_runs(ClusterJobs(), REPO)

    assert store.hget("roadmap:v1:run:owner/infra:8f3c", "ended_at") == ended


def test_reconcile_writes_the_end_and_the_counts_of_a_finished_job(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    _launch()
    start = store.hgetall(RECORD)
    _finish(jobs, "Complete", json.dumps(COUNTS))

    reconcile_runs(ClusterJobs(), REPO)

    assert store.hgetall(RECORD) == {
        **start,
        "ended_at": ENDED,
        "state": "succeeded",
        "requests": "12",
        "input_tokens": "3400",
        "output_tokens": "560",
        "tool_calls": "7",
        "stop_reason": "repaired",
        "limit": "",
    }
    assert [store.ttl(key) for key in (RECORD, *INDEXES)] == [TTL] * 4


def test_the_recover_row_of_the_service_writes_the_end(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    """The reconcile step is a part of the poll of the Service."""
    _launch()
    _finish(jobs, "Complete", None)
    (row,) = [row for row in NO_MODEL_ROWS if row.name == "recover"]

    row.runner(InMemoryRoadmapStore(repo=REPO), repo=REPO)

    assert store.hget(RECORD, "ended_at") == ENDED


def test_a_failed_job_with_no_termination_message_has_a_state_and_no_counts(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    _launch()
    start = store.hgetall(RECORD)
    _finish(jobs, "Failed", None)

    reconcile_runs(ClusterJobs(), REPO)

    assert store.hgetall(RECORD) == {**start, "ended_at": ENDED, "state": "failed"}


@pytest.mark.parametrize(
    "message",
    [
        "Traceback: a line of the log",
        json.dumps({**COUNTS, "answer": "text of a tool answer"}),
        json.dumps({**COUNTS, "stop_reason": "the text of a prompt"}),
    ],
)
def test_a_termination_message_with_text_gives_no_counts_and_one_warning(
    jobs: FakeCluster, store: FakeValkey, caplog: pytest.LogCaptureFixture, message: str
) -> None:
    _launch()
    start = store.hgetall(RECORD)
    _finish(jobs, "Complete", message)

    reconcile_runs(ClusterJobs(), REPO)

    assert store.hgetall(RECORD) == {**start, "ended_at": ENDED, "state": "succeeded"}
    assert len(_warnings(caplog)) == 1


def test_reconcile_marks_a_record_whose_job_is_absent_as_gone(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    _launch()
    start = store.hgetall(RECORD)
    jobs.custom_objects.objects[JOBS] = []

    reconcile_runs(ClusterJobs(), REPO)

    assert store.hgetall(RECORD) == {**start, "gone": "true"}
    assert [store.ttl(key) for key in (RECORD, *INDEXES)] == [TTL] * 4


def test_reconcile_leaves_the_record_of_a_running_job(jobs: FakeCluster, store: FakeValkey) -> None:
    _launch()
    start = store.hgetall(RECORD)

    reconcile_runs(ClusterJobs(), REPO)

    assert store.hgetall(RECORD) == start


def test_reconcile_writes_no_record_for_a_job_without_the_service_labels(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    _launch()
    jobs.custom_objects.objects[JOBS].append(
        {
            "metadata": {"name": "other", "namespace": "devops", "uid": "7777", "labels": {}},
            "status": {"conditions": [{"type": "Complete", "status": "True"}]},
        }
    )
    _finish(jobs, "Complete", None)

    reconcile_runs(ClusterJobs(), REPO)

    assert sorted(store.keys("roadmap:v1:run:*")) == [RECORD]


def test_the_reconcile_step_makes_no_job_request_with_no_open_record(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    reconcile_runs(ClusterJobs(), REPO)

    assert jobs.custom_objects.calls == []


def test_a_failed_write_of_the_start_record_does_not_fail_the_job(
    jobs: FakeCluster,
    store: FakeValkey,
    valkey_server: FakeServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    valkey_server.connected = False

    name = _launch()

    assert (name, _job(jobs)["metadata"]["uid"]) == (JOB, "8f3c")
    assert len(_warnings(caplog)) == 1


def test_a_failed_write_of_the_end_record_does_not_fail_the_step(
    jobs: FakeCluster,
    store: FakeValkey,
    valkey_server: FakeServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _launch()
    _finish(jobs, "Complete", json.dumps(COUNTS))
    listing = jobs.custom_objects.list_namespaced_custom_object

    def list_then_lose_valkey(*args: Any, **kwargs: Any) -> Any:
        valkey_server.connected = False
        return listing(*args, **kwargs)

    jobs.custom_objects.list_namespaced_custom_object = list_then_lose_valkey  # type: ignore[method-assign]

    reconcile_runs(ClusterJobs(), REPO)

    assert len(_warnings(caplog)) == 1


def test_with_no_valkey_of_the_roadmap_there_is_no_record(
    jobs: FakeCluster, valkey_server: FakeServer
) -> None:
    """A workstation: `roadmap.state.url` names no Valkey."""
    install_roadmap_state_tier(None)

    name = _launch()
    reconcile_runs(ClusterJobs(), REPO)

    assert (name, FakeValkey(server=valkey_server).keys("*")) == (JOB, [])


WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")


def test_a_scoped_intake_workflow_writes_the_start_record(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    """The create response of a Workflow holds its uid, which is the run id (ADR 0029, #10601)."""
    from devops_cli.roadmap.intake_submit import submit_scoped_intake

    submit_scoped_intake(REPO, 42)

    record = store.hgetall(RECORD)
    record.pop("started_at")
    assert record["run_id"] == "8f3c"
    assert (record["row"], record["item"], record["repo"]) == ("intake", "42", REPO)
    assert [store.zscore(index, member) is not None for index, member in MEMBERS.items()] == [
        True
    ] * 3


def test_a_workflow_that_ended_gets_its_end_and_a_gone_workflow_is_marked(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    """The reconcile step lists the Workflows of the row: it writes the end time and the phase
    of a Workflow that ended, and `gone` for one that left the cluster (#10601)."""
    from devops_cli.roadmap.intake_submit import submit_scoped_intake

    submit_scoped_intake(REPO, 42)
    workflow = jobs.custom_objects.objects[WORKFLOWS][0]
    workflow["status"] = {"phase": "Succeeded", "finishedAt": ENDED}

    reconcile_runs(ClusterJobs(), REPO)
    ended = store.hgetall(RECORD)

    jobs.custom_objects.objects[WORKFLOWS].clear()
    store.hdel(RECORD, "ended_at", "state")
    reconcile_runs(ClusterJobs(), REPO)

    assert (ended["state"], ended["ended_at"], store.hget(RECORD, "gone")) == (
        "succeeded",
        ENDED,
        "true",
    )


def test_reconcile_writes_counts_from_finished_workflow_output_parameter(
    jobs: FakeCluster, store: FakeValkey
) -> None:
    """A finished Workflow with `status.outputs.parameters` `counts` writes run counts (#10602)."""
    from devops_cli.roadmap.intake_submit import submit_scoped_intake

    submit_scoped_intake(REPO, 42)
    workflow = jobs.custom_objects.objects[WORKFLOWS][0]
    workflow["status"] = {
        "phase": "Succeeded",
        "finishedAt": ENDED,
        "outputs": {"parameters": [{"name": "counts", "value": json.dumps(COUNTS)}]},
    }

    reconcile_runs(ClusterJobs(), REPO)
    record = store.hgetall(RECORD)

    assert record["state"] == "succeeded"
    assert record["ended_at"] == ENDED
    assert record["requests"] == "12"
    assert record["input_tokens"] == "3400"
    assert record["output_tokens"] == "560"
    assert record["tool_calls"] == "7"
    assert record["stop_reason"] == "repaired"


def test_reconcile_warns_and_keeps_end_when_workflow_counts_output_is_invalid(
    jobs: FakeCluster, store: FakeValkey, caplog: pytest.LogCaptureFixture
) -> None:
    """Invalid JSON in a Workflow's `counts` output logs a warning and still records end (#10602)."""
    from devops_cli.roadmap.intake_submit import submit_scoped_intake

    submit_scoped_intake(REPO, 42)
    workflow = jobs.custom_objects.objects[WORKFLOWS][0]
    workflow["status"] = {
        "phase": "Succeeded",
        "finishedAt": ENDED,
        "outputs": {"parameters": [{"name": "counts", "value": "{not-json"}]},
    }

    reconcile_runs(ClusterJobs(), REPO)
    record = store.hgetall(RECORD)

    assert record["state"] == "succeeded"
    assert record["ended_at"] == ENDED
    assert "requests" not in record
    assert any("no counts" in rec.getMessage() for rec in caplog.records)


@pytest.mark.parametrize(
    "status",
    [
        {},
        {"outputs": "bad"},
        {"outputs": {"parameters": "bad"}},
        {"outputs": {"parameters": [{"name": "other", "value": "x"}]}},
    ],
)
def test_workflow_counts_output_returns_empty_when_counts_parameter_missing(
    status: dict[str, Any],
) -> None:
    """Missing or malformed `status.outputs.parameters` returns an empty string (#10602)."""
    assert _workflow_counts_output(status) == ""
