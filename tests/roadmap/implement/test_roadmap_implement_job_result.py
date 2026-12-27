"""The `implement` row logs one result line for each runner Job that ended (#4845)."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest

from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.roadmap.run import NO_MODEL_ROWS
from devops_cli.roadmap.stores.store import CloseReason, ImplementRecordKey, Item, ItemField
from tests.support.fakes.github import GitHubApiFake
from tests.support.fakes.kubernetes import FakeCluster, pod, status, terminated, waiting
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.roadmap_implement import route_pull_status, seed_staged
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_stage import STAGE_REPO, StageRepo

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "app_slug", "openspec_passes"),
    pytest.mark.live("git"),
]

IMPLEMENT_ROW = next(row for row in NO_MODEL_ROWS if row.name == "implement")
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
CRONJOBS = ("batch", "v1", "cronjobs")
STARTED = "2026-11-12T10:00:00Z"
ENDED = "2026-11-12T10:20:00Z"
# The counts of the tool calls that the runner of a Job records with its result.
BRAIN = json.dumps({"arm": "digest", "exposed": ["a1", "b2"], "wrong_flags": 1})
TOOLS = json.dumps({"calls": 37, "errors": 2, "top": "shell", "class": "exit_nonzero"})


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def api(github_api: GitHubApiFake) -> GitHubApiFake:
    route_pull_status(github_api)
    return github_api


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [cronjob_template(RUNNER_TEMPLATE)]
    return cluster


def _held(store: InMemoryRoadmapStore, number: int) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _ended_job(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    kube: FakeCluster,
    condition: str,
    *,
    earlier: dict[ImplementRecordKey, str] | None = None,
) -> tuple[int, str]:
    """One round makes the Job of a Staged item, and the Job controller then ends it: it started
    at `STARTED` and got `condition` at `ENDED`. `earlier` holds the marks that an earlier Job of
    the item left in its record."""
    number = seed_staged(store)
    if earlier:
        store.set_marks(_held(store, number), earlier)
    IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=repo.clone)
    job: dict[str, Any] = kube.custom_objects.objects[WORKFLOWS][0]
    job["status"] = {
        "startedAt": STARTED,
        "finishedAt": ENDED,
        "phase": "Succeeded" if condition == "Complete" else "Failed",
    }
    kube.core.answers["list_namespaced_pod"] = [
        pod(f"{job['metadata']['name']}-x1", namespace="devops")
    ]
    return number, job["metadata"]["name"]


def test_a_job_that_the_kernel_killed_logs_a_stopped_attempt_with_its_class_and_seconds(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    number, name = _ended_job(store, staged_repo, kube, "Failed")
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    kube.core.answers["read_namespaced_pod_log"] = "MemoryError: Cannot allocate memory\n"

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    assert result_fields(caplog) == [
        {
            "job": "implement",
            "repo": STAGE_REPO,
            "item": f"#{number}",
            "result": "stopped",
            "success": "false",
            "class": "oom",
            "infra": "true",
            "first_pass": "false",
            "effort": "low",
            "attempt": "1",
            "repair_rounds": "0",
            "tokens": "0",
            "seconds": "1200",
            "step": "none",
            "error": "none",
            "pipeline": "1",
            "unit": name,
        }
    ]


def test_a_stop_that_the_runner_recorded_logs_its_step_key_and_its_error(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A query of Loki groups the stops by `step` and `error`. The line holds the key of the step,
    as a name, and no text of the reason (#9275)."""
    number, name = _ended_job(store, staged_repo, kube, "Complete")
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={
            ImplementRecordKey.RESULT: "stopped",
            ImplementRecordKey.STOPPED: "pull request",
            ImplementRecordKey.FAILURE: "plan_defect",
            ImplementRecordKey.STOP_STEP: "pull_request",
            ImplementRecordKey.STOP_ERROR: "PublishRefusedError",
        },
    )
    kube.core.answers["read_namespaced_pod_log"] = "The run stopped.\n"

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    assert result_fields(caplog) == [
        {
            "job": "implement",
            "repo": STAGE_REPO,
            "item": f"#{number}",
            "result": "stopped",
            "success": "false",
            "class": "plan_defect",
            "infra": "false",
            "first_pass": "false",
            "effort": "low",
            "attempt": "1",
            "repair_rounds": "0",
            "tokens": "0",
            "seconds": "1200",
            "step": "pull_request",
            "error": "PublishRefusedError",
            "pipeline": "1",
            "unit": name,
        }
    ]


def test_a_killed_job_of_an_item_that_closed_during_its_run_logs_the_class_of_its_pod_end(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The pull request of the item merged while the Job ran, so the item is closed and the
    report stops nothing. The kernel killed the container `agent` for its memory: the line still
    holds the class of that end, which is a cut of the infrastructure (#8176)."""
    number, name = _ended_job(store, staged_repo, kube, "Failed")
    store.close(number, CloseReason.COMPLETED)
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            f"{name}-x1",
            namespace="devops",
            init_containers=("prepare", "agent"),
            containers=("publish",),
            init_statuses=[
                status("prepare", terminated(0)),
                status("agent", terminated(137, "OOMKilled")),
            ],
            statuses=[status("publish", waiting("PodInitializing"))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = {("devops", f"{name}-x1", "agent"): b""}

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    assert result_fields(caplog) == [
        {
            "job": "implement",
            "repo": STAGE_REPO,
            "item": f"#{number}",
            "result": "stopped",
            "success": "false",
            "class": "oom",
            "infra": "true",
            "first_pass": "false",
            "effort": "low",
            "attempt": "1",
            "repair_rounds": "0",
            "tokens": "0",
            "seconds": "1200",
            "step": "none",
            "error": "none",
            "pipeline": "1",
            "unit": name,
        }
    ]
    assert _held(store, number).job_record.get(ImplementRecordKey.STOPPED) is None


def test_a_job_that_left_no_result_logs_no_counts_of_an_earlier_job(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The record of the item holds the tool counts and the repair rounds of an earlier Job. The
    write that records the new Job clears them, so the line of a Job that left no result holds
    none of them (#8176)."""
    number, _ = _ended_job(
        store,
        staged_repo,
        kube,
        "Failed",
        earlier={
            ImplementRecordKey.TOOLS: TOOLS,
            ImplementRecordKey.BRAIN: BRAIN,
            ImplementRecordKey.REPAIR_ROUNDS: "2",
        },
    )
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    kube.core.answers["read_namespaced_pod_log"] = "MemoryError: Cannot allocate memory\n"

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    (line,) = result_fields(caplog)
    assert (
        line["result"],
        line["repair_rounds"],
        sorted(key for key in line if key.startswith(("tool_", "brain_"))),
    ) == ("stopped", "0", [])


@pytest.mark.parametrize(
    ("held", "fields"),
    [
        (
            BRAIN,
            {
                "brain_arm": "digest",
                "brain_exposed_count": "2",
                "brain_wrong_flags": "1",
                "brain_unsent": "0",
                "brain_dropped": "0",
                "brain_exposed": '["a1","b2"]',
            },
        ),
        ('{"arm":"digest","exposed":["a b"]}', {}),
        ("no JSON", {}),
    ],
    ids=["recorded", "an-id-of-another-form", "no-json"],
)
def test_the_line_of_a_job_holds_what_its_run_got_of_the_brain(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    held: str,
    fields: dict[str, str],
) -> None:
    """`publish` of the run records the arm and the ids, and the Service writes the line. A person
    can edit the record in the body of the item, so a text of another form gives no field
    (#9695)."""
    number, _ = _ended_job(store, staged_repo, kube, "Complete")
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "In Review",
        marks={
            ImplementRecordKey.RESULT: "drafted",
            ImplementRecordKey.PR: "42",
            ImplementRecordKey.BRAIN: held,
        },
    )
    kube.core.answers["read_namespaced_pod_log"] = "The draft pull request is open.\n"

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    (line,) = result_fields(caplog)
    assert {key: value for key, value in line.items() if key.startswith("brain_")} == fields


def test_a_job_whose_runner_ended_at_the_draft_logs_a_success(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The line of a Job that ended at the draft names the draft (`pull`), so the job grade scores
    the lines of one pull request by that pull request (#6559). It holds the counts of the tool
    calls that the runner recorded with its result (#5179)."""
    number, name = _ended_job(store, staged_repo, kube, "Complete")
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "In Review",
        marks={
            ImplementRecordKey.RESULT: "drafted",
            ImplementRecordKey.PR: "42",
            ImplementRecordKey.REPAIR_ROUNDS: "2",
            ImplementRecordKey.SPEND: json.dumps({"input_tokens": 800, "output_tokens": 200}),
            ImplementRecordKey.TOOLS: TOOLS,
        },
    )
    kube.core.answers["read_namespaced_pod_log"] = "The draft pull request is open.\n"

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    assert result_fields(caplog) == [
        {
            "job": "implement",
            "repo": STAGE_REPO,
            "item": f"#{number}",
            "result": "drafted",
            "success": "true",
            "class": "none",
            "infra": "false",
            "first_pass": "false",
            "effort": "low",
            "attempt": "1",
            "repair_rounds": "2",
            "tokens": "1000",
            "seconds": "1200",
            "tool_calls": "37",
            "tool_errors": "2",
            "pull": "42",
            "tool_error_top": "shell",
            "tool_error_class": "exit_nonzero",
            "pipeline": "1",
            "unit": name,
        }
    ]


def test_implement_job_result_logs_model_route_and_input_token_percentiles(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """`implement` runner model/token stats flow through `TOOLS` onto the result line (#5176)."""
    from devops_cli.roadmap.phases.agent import ToolStats

    number, _ = _ended_job(store, staged_repo, kube, "Complete")
    tools_payload = ToolStats(
        calls=5,
        errors=0,
        model="deepseek-v4.1-flash-1214",
        route="openrouter/deepseek/deepseek-v4.1-flash-1214",
        models=2,
        input_tokens_p50=3000,
        input_tokens_max=8000,
        cost_usd_micros=4200,
    ).model_dump(exclude_none=True)
    tools_payload["class"] = tools_payload.pop("error_class")
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "In Review",
        marks={
            ImplementRecordKey.RESULT: "drafted",
            ImplementRecordKey.PR: "43",
            ImplementRecordKey.REPAIR_ROUNDS: "0",
            ImplementRecordKey.SPEND: json.dumps({"input_tokens": 12000, "output_tokens": 500}),
            ImplementRecordKey.TOOLS: json.dumps(tools_payload),
        },
    )
    kube.core.answers["read_namespaced_pod_log"] = "The draft pull request is open.\n"

    with caplog.at_level(logging.INFO):
        IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=staged_repo.clone)

    (line,) = result_fields(caplog)
    assert (
        line["model"],
        line["route"],
        line["models"],
        line["input_tokens_p50"],
        line["input_tokens_max"],
        line["cost_usd_micros"],
    ) == (
        "deepseek-v4.1-flash-1214",
        "openrouter/deepseek/deepseek-v4.1-flash-1214",
        "2",
        "3000",
        "8000",
        "4200",
    )
