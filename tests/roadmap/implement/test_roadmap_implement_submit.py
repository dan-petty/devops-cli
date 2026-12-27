"""The `implement` row of the Service's status lane: a round creates one runner Job for a Staged
item, creates no second one while a Job of the repository runs, and reports a Job that ended
(#2667).

Git runs for real on a clone with an `origin`, GitHub and the Kubernetes API are faked at their
edges, and the CronJob template is the committed manifest `k8s/devops/cronjob-runner.yaml`.
"""

from __future__ import annotations

import copy
import json
import logging
import shutil
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
from kubernetes.client.rest import ApiException
from markdown_it import MarkdownIt

from devops_cli.ai.client import models
from devops_cli.config.constants import (
    CONST_K8S_SERVICE_HOST_ENV,
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT,
)
from devops_cli.exceptions.git import GitHubRateLimitError
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.exceptions.roadmap import RoadmapImplementError, RoadmapStageError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import (
    BRANCH_ANNOTATION,
    IMPLEMENT_WORKFLOW_TEMPLATE,
    ITEM_LABEL,
    OWNER_LABEL,
    REPO_LABEL,
    RUNNER_TEMPLATE,
    WORKTREE_ANNOTATION,
    implement_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.failure import FailureClass, failure_lines
from devops_cli.roadmap.implement.consecutive_failures import get_consecutive_failures
from devops_cli.roadmap.implement.implement import parse_implement_filters, plan_implement
from devops_cli.roadmap.implement.implement_submit import run_implement_round
from devops_cli.roadmap.job_launcher import CREATED_AT_ANNOTATION
from devops_cli.roadmap.job_result import job_lines_to_stderr
from devops_cli.roadmap.planned import PlannedChanges
from devops_cli.roadmap.run import INTAKE_ROWS, MODEL_ROWS, NO_MODEL_ROWS, JobOutcome
from devops_cli.roadmap.stage.stage import StagedChange, StagePlan, StageTarget
from devops_cli.roadmap.stage.stage_size import StageSize
from devops_cli.roadmap.status_sync import StatusFacts, write_status
from devops_cli.roadmap.stores.store import (
    CloseReason,
    ImplementRecordKey,
    ImplementResult,
    Item,
    ItemField,
    StageRecordKey,
)
from devops_cli.telemetry.instruments import (
    SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES,
    SERVICE_IMPLEMENT_FAILURES_TOTAL,
    SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP,
    SERVICE_IMPLEMENT_JOBS_TOTAL,
    SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL,
    SERVICE_IMPLEMENT_TOKENS_TOTAL,
)
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.github import GitHubApiFake, github_json
from tests.support.fakes.kubernetes import (
    FakeCluster,
    node,
    pod,
    running,
    status,
    terminated,
    waiting,
)
from tests.support.fakes.otlp import FakeCollector, counter_value, gauge_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import (
    cronjob_template,
)
from tests.support.roadmap_implement import (
    BODY,
    BRANCH,
    CHANGE_DIR,
    OPEN_DRAFT,
    PROPOSAL,
    PULL,
    TASKS,
    TITLE,
    branch_of,
    merge_plan,
    push_staged_branch,
    route_pull_status,
    seed_staged,
)
from tests.support.roadmap_stage import STAGE_REPO, StageRepo, apply_stage

pytestmark = [
    pytest.mark.usefixtures("keyring_store", "app_slug", "openspec_passes"),
    pytest.mark.live("git"),
]

IMPLEMENT_ROW = next(row for row in NO_MODEL_ROWS if row.name == "implement")
JOBS = ("batch", "v1", "jobs")
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
CRONJOBS = ("batch", "v1", "cronjobs")
MARKER = "<!-- devops roadmap implement -->"
SECOND_PULL = 6
NO_PLANS = PlannedChanges("main", {}, {})
A_TOKEN = "ghs_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"  # a fake token for the masking test


_TEST_OTLP: FakeCollector | None = None


@pytest.fixture(autouse=True)
def _collector(otlp: FakeCollector) -> None:
    """Each test reads the implement counters of its own round from the OTLP export."""
    global _TEST_OTLP
    _TEST_OTLP = otlp


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def api(github_api: GitHubApiFake) -> GitHubApiFake:
    route_pull_status(github_api)
    route_pull_status(github_api, pull=SECOND_PULL, branch=branch_of(2))
    return github_api


@pytest.fixture
def template() -> dict[str, Any]:
    return cronjob_template(RUNNER_TEMPLATE)


@pytest.fixture
def kube(cluster: FakeCluster, template: dict[str, Any]) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [copy.deepcopy(template)]
    return cluster


@pytest.fixture
def built(cluster: FakeCluster) -> FakeCluster:
    """The cluster with the runner CronJob that the test builds (#6082), so a test reads no
    committed manifest."""
    cluster.custom_objects.objects[CRONJOBS] = [cronjob_template(RUNNER_TEMPLATE)]
    return cluster


DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64


def _roll(cluster: FakeCluster, digest: str | None) -> None:
    """The deploy puts `digest` into the image of the template, or takes it out."""
    cronjob = cluster.custom_objects.objects[CRONJOBS][0]
    (container,) = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][:1]
    container["image"] = "ghcr.io/example/runner:latest" + (f"@{digest}" if digest else "")


def _round(store: InMemoryRoadmapStore, repo: StageRepo) -> JobOutcome:
    """One round of the row, as the Service runs it in its model clone."""
    return IMPLEMENT_ROW.runner(store=store, repo=STAGE_REPO, clone_path=repo.clone)


def _jobs(cluster: FakeCluster) -> list[dict[str, Any]]:
    return cluster.custom_objects.objects.get(WORKFLOWS, [])


def _creates(cluster: FakeCluster) -> list[dict[str, Any]]:
    return [
        call[1]["body"]
        for call in cluster.custom_objects.calls
        if call[0] == "create_namespaced_custom_object"
    ]


def _held(store: InMemoryRoadmapStore, number: int = 1) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _record(store: InMemoryRoadmapStore, number: int = 1) -> dict[str, str | None]:
    item = store.item(number)
    assert item is not None
    return {str(key): value for key, value in item.job_record.items()}


def _end(cluster: FakeCluster, condition: str, index: int = 0) -> None:
    """The Argo controller marks Workflow `index` Succeeded or Failed."""
    _jobs(cluster)[index]["status"] = {
        "phase": "Succeeded" if condition == "Complete" else "Failed",
    }


def _comments(store: InMemoryRoadmapStore, number: int = 1) -> list[str]:
    return [comment.body for comment in store.comments_on(number)]


def test_the_row_follows_metrics_on_the_status_lane_runs_on_a_clone_and_is_due_every_seven_minutes() -> (
    None
):
    """The row calls no model, so it is not on the model lane, where a long refine round would
    hold it back (#2757)."""
    names = [row.name for row in NO_MODEL_ROWS]
    assert (
        names,
        [row.name for row in INTAKE_ROWS],
        [row.name for row in MODEL_ROWS],
        IMPLEMENT_ROW.needs_clone,
        IMPLEMENT_ROW.first_run_due,
        IMPLEMENT_ROW.interval,
        IMPLEMENT_ROW.cadence is not None,
    ) == (
        [
            "recover",
            "task",
            "metrics",
            "implement",
            "watch",
            "retitle",
            "stage",
            "cleanup",
            "open",
            "release_comments",
            "redeliver",
            "onboard",
            "incident",
            "inherit",
            "github_status",
            "cloudflare_status",
        ],
        ["intake"],
        ["refine", "alternatives"],
        True,
        True,
        None,
        True,
    )


def _workflow_params(workflow: dict[str, Any]) -> dict[str, str]:
    return {entry["name"]: entry["value"] for entry in workflow["spec"]["arguments"]["parameters"]}


def test_a_round_creates_one_job_for_a_staged_item_with_its_args_and_a_token_for_its_repository(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)

    outcome = _round(store, staged_repo)

    (workflow,) = _jobs(kube)
    params = _workflow_params(workflow)
    record = _record(store, number)
    assert (
        outcome,
        workflow["kind"],
        workflow["apiVersion"],
        set(workflow["spec"]),
        workflow["spec"]["workflowTemplateRef"],
        params,
        workflow["metadata"]["name"].startswith("devops-cli-implement-"),
        record["implement.job"] == workflow["metadata"]["name"],
        "implement.job_state" in record and record["implement.job_state"] is not None,
        kube.custom_objects.objects.get(JOBS, []),
    ) == (
        JobOutcome(queue=1),
        "Workflow",
        "argoproj.io/v1alpha1",
        {"workflowTemplateRef", "arguments"},
        {"name": IMPLEMENT_WORKFLOW_TEMPLATE},
        {
            "repo": STAGE_REPO,
            "repository": "example/roadmap",
            "owner": "example",
            "name": "roadmap",
            "lock": "example.roadmap",
            "item": str(number),
            "branch": branch_of(number),
            "worktree": str(staged_repo.clone),
        },
        True,
        True,
        False,
        [],
    )


def test_the_job_of_a_round_equals_the_job_that_implement_workflow_builds_for_the_same_inputs(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The probe of the Workflow creates builds its implement Workflow with `implement_workflow`,
    so a body that the round sends and the probe body differ only by a different input (#9493,
    #3105)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    (real,) = _creates(kube)
    annotations = real["metadata"]["annotations"]
    body = implement_workflow(
        RepoRef(STAGE_REPO),
        number,
        real["metadata"]["name"],
        branch=annotations[BRANCH_ANNOTATION],
        worktree=annotations[WORKTREE_ANNOTATION],
        now=datetime.fromtimestamp(
            int(annotations[CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT]), UTC
        ),
    )

    kube.custom_objects.objects[WORKFLOWS] = []  # the name is free again, as for a probe
    ClusterJobs().create_workflow(body)

    assert _creates(kube)[1] == real


def test_a_round_creates_one_job_for_a_planned_item_whose_branch_is_gone(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    merge_plan(stage_repo, number)

    _round(store, stage_repo)

    (workflow,) = _jobs(kube)
    assert workflow["spec"]["workflowTemplateRef"] == {"name": IMPLEMENT_WORKFLOW_TEMPLATE}
    assert _workflow_params(workflow) == {
        "repo": STAGE_REPO,
        "repository": "example/roadmap",
        "owner": "example",
        "name": "roadmap",
        "lock": "example.roadmap",
        "item": str(number),
        "branch": branch_of(number),
        "worktree": str(stage_repo.clone),
    }
    assert kube.custom_objects.objects.get(JOBS, []) == []
    assert _record(store, number)["implement.job"] == workflow["metadata"]["name"]


def _plan_of(pages: int) -> str:
    """The `tasks.md` of the tests, with `pages` more new files in extra groups so each group
    stays under 5 changes. It names 3 files without a page and 3 + `pages` with them."""
    if not pages:
        return TASKS
    groups = []
    chunk_size = 5
    page_numbers = list(range(1, pages + 1))
    for i, start in enumerate(range(0, len(page_numbers), chunk_size), start=3):
        chunk = page_numbers[start : start + chunk_size]
        changes = ", ".join(f"`docs/page{n}.md` (new)" for n in chunk)
        groups.append(
            f"\n## {i}. Extra group {i}\n\n"
            f"Reads: `CONTEXT.md`. Changes: {changes}.\n\n"
            f"- [ ] {i}.1 Add documentation files for part {i}\n"
            f"  - Verification: `$ uv run pytest tests/test_shout.py`\n"
        )
    return TASKS + "".join(groups)


@pytest.mark.usefixtures("no_continuation")
def test_a_plan_with_few_files_gets_the_same_job_as_a_plan_with_many(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """Every implement Workflow uses WorkflowTemplate `roadmap-implement` with no pod overrides,
    so the number of files of a plan does not size the Workflow (#8213, #3105)."""
    push_staged_branch(stage_repo, tasks=_plan_of(0))
    seed_staged(store)
    _round(store, stage_repo)
    _end(kube, "Complete")
    push_staged_branch(stage_repo, tasks=_plan_of(9), number=2)
    seed_staged(store, pull=SECOND_PULL)

    _round(store, stage_repo)

    few, many = _jobs(kube)
    assert (
        few["spec"]["workflowTemplateRef"],
        many["spec"]["workflowTemplateRef"],
        set(few["spec"]),
        set(many["spec"]),
    ) == (
        {"name": IMPLEMENT_WORKFLOW_TEMPLATE},
        {"name": IMPLEMENT_WORKFLOW_TEMPLATE},
        {"workflowTemplateRef", "arguments"},
        {"workflowTemplateRef", "arguments"},
    )


def test_no_second_job_is_created_while_the_first_runs_also_for_another_staged_item(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    push_staged_branch(staged_repo, number=2)
    seed_staged(store, pull=SECOND_PULL)

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (len(_creates(kube)), _record(store, 2).get("implement.job")) == (1, None)


def test_a_running_job_of_another_repository_does_not_block_this_one(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    kube.custom_objects.objects[JOBS] = [
        {
            "metadata": {
                "name": "devops-cli-runner-other",
                "namespace": "devops",
                "labels": {"implement-repo": "0000000000000000"},
            }
        }
    ]
    seed_staged(store)

    _round(store, staged_repo)

    assert len(_creates(kube)) == 1


def _fix_job(*, suspend: bool) -> dict[str, Any]:
    """A fix-checks Job of the watch row of the repository in the cluster, created now, waiting
    suspended or running (#5027). A waiting Job holds a place only while its repository is in
    `service.repos` and it waits within `roadmap.fix_checks.max_wait_minutes` (#6018)."""
    ref = RepoRef(STAGE_REPO)
    return {
        "metadata": {
            "name": "devops-cli-fix-checks-project-9-0123456789",
            "namespace": "devops",
            "labels": {
                "app.kubernetes.io/managed-by": "devops-cli",
                "app.kubernetes.io/component": "roadmap-fix-checks",
                OWNER_LABEL: ref.owner_label,
                REPO_LABEL: ref.repo_label,
            },
            "annotations": {CREATED_AT_ANNOTATION: str(int(time.time()))},
        },
        "spec": {"suspend": suspend},
    }


def test_a_waiting_fix_job_goes_before_a_new_implement_job(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    """With one place for a model Job, a fix-checks Job that waits suspended holds it: the round
    creates no implement Job and waits. Once the fix Job runs and a place is free, it holds no
    implement lock: it has its own component and no label `implement-repo` (#5027)."""
    config(roadmap={"model_jobs": 1}, service={"repos": [STAGE_REPO]})
    kube.custom_objects.objects[JOBS] = [_fix_job(suspend=True)]
    seed_staged(store)

    waited = run_implement_round(store, repo=STAGE_REPO, source=staged_repo.clone)
    held = (_creates(kube), waited.waiting, _record(store).get("implement.job"))
    config(roadmap={"model_jobs": 2})
    kube.custom_objects.objects[JOBS] = [_fix_job(suspend=False)]
    _round(store, staged_repo)

    assert (held, len(_creates(kube))) == (([], True, None), 1)


def test_a_running_job_of_this_repository_that_no_item_records_blocks_a_new_one(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    store.set_marks(store.item(1), {ImplementRecordKey.JOB: None})  # type: ignore[arg-type]
    push_staged_branch(staged_repo, number=2)
    seed_staged(store, pull=SECOND_PULL)

    _round(store, staged_repo)

    assert len(_creates(kube)) == 1


def test_a_job_that_a_person_starts_after_the_plan_gets_no_second_job_from_the_round(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The round plans with git and network reads. A runner Job that `devops roadmap implement
    --item` starts in that time is seen when the round lists the Jobs again before it creates."""
    from devops_cli.k8s.cluster_job import repository_label

    number = seed_staged(store)
    real_plan = plan_implement

    def plan_then_start(*args: Any, **kwargs: Any) -> Any:
        plan = real_plan(*args, **kwargs)
        kube.custom_objects.objects[JOBS] = [
            {
                "metadata": {
                    "name": "devops-cli-runner-by-hand",
                    "namespace": "devops",
                    "labels": {"implement-repo": repository_label(STAGE_REPO)},
                }
            }
        ]
        return plan

    monkeypatch.setattr(
        "devops_cli.roadmap.implement.implement_submit.plan_implement", plan_then_start
    )

    _round(store, staged_repo)

    assert (_creates(kube), _owner(store, number), _record(store, number).get("implement.job")) == (
        [],
        (None, []),
        None,
    )


def test_a_round_takes_a_staged_item_while_another_item_is_in_review(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The plan draft of the item is open, and the item in In Review makes the Status sweep read
    the open pull requests. The sweep leaves the staged item, so the round creates its Job
    (#11405)."""
    staged = seed_staged(store, status="New")
    in_review = seed_staged(store, status="New")
    for number, label in ((staged, "Ready"), (in_review, "In Review")):
        pull = store.seed_pull("plan", head_ref=branch_of(number), draft=True)
        marks = {StageRecordKey.PR: str(pull)}
        store.set_field(_held(store, number), ItemField.STATUS, label, marks=marks)
        route_pull_status(api, pull=pull, branch=branch_of(number))

    _round(store, staged_repo)

    assert (
        [_workflow_params(job)["item"] for job in _jobs(kube)],
        _held(store, in_review).status,
    ) == ([str(staged)], "In Review")


def test_a_job_that_finished_its_item_is_recorded_with_no_second_report(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The finished comment of the runner is the report of the run: the round records the state
    of the Job and posts no comment that repeats the end of its log (#6194). The round still reads
    the log first, so a stop that the runner writes in that time keeps its class (#3476)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    item = store.item(number)
    assert item is not None
    store.seed_pull("delivery draft", head_ref=f"feat/{number}-delivery", draft=True)
    store.set_field(
        item,
        ItemField.STATUS,
        "In Review",
        marks={ImplementRecordKey.RESULT: ImplementResult.DRAFTED.value},
    )
    _end(kube, "Complete")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"Took 1 item(s).\nauthorization: {A_TOKEN}\n"

    _round(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert (
        held.status,
        _record(store, number)["implement.job_state"],
        _record(store, number).get("implement.stopped"),
        [c for c in _comments(store, number) if c.startswith(MARKER)],
        len(_creates(kube)),
    ) == ("In Review", "succeeded", None, [], 1)
    log_call = next(c for c in kube.core.calls if c[0] == "read_namespaced_pod_log")
    pod_call = next(c for c in kube.core.calls if c[0] == "list_namespaced_pod")
    assert (log_call[1]["name"], log_call[1]["tail_lines"], pod_call[1]["label_selector"]) == (
        f"{name}-x1",
        40,
        f"workflows.argoproj.io/workflow={name}",
    )


def test_a_job_whose_runner_wrote_its_stop_is_recorded_with_no_second_report(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, built: FakeCluster
) -> None:
    """The stop comment of the runner is the one copy of the stop report: the round records the
    state of the Job and posts no comment that repeats the end lines of its log (#6194)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(built)[0]["metadata"]["name"]
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={
            ImplementRecordKey.STOPPED: "group 2",
            ImplementRecordKey.FAILURE: FailureClass.PROVIDER.value,
            ImplementRecordKey.RESULT: ImplementResult.STOPPED.value,
        },
    )
    _end(built, "Failed")
    built.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    built.core.answers["read_namespaced_pod_log"] = "Failure class provider. Action left: retry.\n"

    _round(store, staged_repo)

    assert (
        [c for c in _comments(store, number) if c.startswith(MARKER)],
        _record(store, number)["implement.job_state"],
        _record(store, number)["implement.stopped"],
    ) == ([], "failed", "group 2")


@pytest.mark.usefixtures("no_continuation")
def test_a_retry_after_a_stop_of_the_runner_clears_one_stop_and_never_loops(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, built: FakeCluster
) -> None:
    """The round posts no Job report after a stop that the runner wrote (#6194), so the comment of
    the clear ends the retry of a person: `implement: retry` clears one stop, and the next stop
    waits for a new retry, with no new Job."""
    number = seed_staged(store)
    _round(store, staged_repo)

    def runner_stops(job: int) -> None:
        """The runner of Job `job` writes its stop and its stop comment, and its Job fails."""
        store.set_field(
            _held(store, number),
            ItemField.STATUS,
            "Blocked",
            marks={
                ImplementRecordKey.STOPPED: "group 2",
                ImplementRecordKey.FAILURE: FailureClass.PROVIDER.value,
                ImplementRecordKey.RESULT: ImplementResult.STOPPED.value,
            },
        )
        store.comment(
            number,
            MESSAGES.roadmap.implement_comment_stopped.format(
                marker=MARKER,
                step="group 2",
                check="",
                failure=failure_lines(FailureClass.PROVIDER),
                table="",
                extensions="",
                reason="    The provider broke.",
                last="none.",
                diff="",
                note="",
            ),
        )
        _end(built, "Failed", job)

    runner_stops(0)
    _round(store, staged_repo)
    store.as_actor("owner").comment(number, "implement: retry")
    _round(store, staged_repo)
    runner_stops(1)
    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (
        len([c for c in _comments(store, number) if "rule `retry`" in c]),
        len(_creates(built)),
        _held(store, number).status,
        _record(store, number)["implement.stopped"],
    ) == (1, 2, "Blocked", "group 2")


def test_a_record_naming_another_items_job_is_skipped_and_reads_no_log(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The record block is text of the issue, which its author can edit. A record on item A that
    names the runner Job of item B leaves that Job alone: the round acts on a Job only for the
    item that its item label names (#5551)."""
    number_b = seed_staged(store)
    _round(store, staged_repo)
    name_b = _jobs(kube)[0]["metadata"]["name"]
    item_b = store.item(number_b)
    assert item_b is not None
    store.seed_pull("delivery", head_ref=f"feat/{number_b}-delivery")
    store.set_field(item_b, ItemField.STATUS, "In Review")
    _end(kube, "Complete")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name_b}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = "Finished successfully.\n"

    number_a = store.seed_issue(
        "fix(roadmap): hostile edit of record",
        fields={ItemField.STATUS: "In Progress", ItemField.PRIORITY: "P1-High"},
        labels=("type/bug", "effort/low"),
    )
    item_a = store.item(number_a)
    assert item_a is not None
    store.set_marks(item_a, {ImplementRecordKey.JOB: name_b})

    kube.core.calls.clear()
    _round(store, staged_repo)

    assert (
        [c for c in _comments(store, number_a) if c.startswith(MARKER)],
        "implement.job_state" in _record(store, number_a),
        _record(store, number_b)["implement.job_state"],
        len([c for c in kube.core.calls if c[0] == "read_namespaced_pod_log"]),
    ) == ([], False, "succeeded", 1)

    kube.core.calls.clear()
    _round(store, staged_repo)

    assert (
        [c for c in _comments(store, number_a) if c.startswith(MARKER)],
        "implement.job_state" in _record(store, number_a),
        [c for c in kube.core.calls if c[0] == "read_namespaced_pod_log"],
    ) == ([], False, [])


def _fences_of_the_report(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, kube: FakeCluster, written: bytes
) -> tuple[str, list[Any]]:
    """Run a Job that ended with the log `written`, and give its report comment and the fenced
    blocks that a CommonMark reader finds in it."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = written

    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    return comment, [t for t in MarkdownIt("commonmark").parse(comment) if t.type == "fence"]


@pytest.mark.usefixtures("no_continuation")
def test_the_log_of_an_ended_job_is_decoded_text_in_one_fenced_block_with_the_secret_masked(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    written = f"Tool call: ok.\n\N{CHECK MARK} Took 1 item(s).\nauthorization: {A_TOKEN}\n".encode()

    comment, fences = _fences_of_the_report(store, staged_repo, kube, written)

    assert (
        len(fences),
        fences[0].content.splitlines()[:2],
        "b'" in comment,
        "\\n" in comment,
        "\\x" in comment,
        A_TOKEN in comment,
        "<masked-github-token>" in fences[0].content,
    ) == (1, ["Tool call: ok.", "\N{CHECK MARK} Took 1 item(s)."], False, False, False, False, True)


@pytest.mark.usefixtures("no_continuation")
def test_the_fence_of_the_log_of_an_ended_job_is_longer_than_a_run_of_backticks_in_it(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    written = b"before\n```\nafter the line that tries to close the block\n"

    _, fences = _fences_of_the_report(store, staged_repo, kube, written)

    assert (len(fences), fences[0].markup, fences[0].content) == (
        1,
        "````",
        "before\n```\nafter the line that tries to close the block\n",
    )


@pytest.mark.usefixtures("no_continuation")
def test_a_job_that_failed_stops_an_item_that_is_in_progress_and_no_job_is_made_again(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    item = store.item(number)
    assert item is not None
    store.set_field(item, ItemField.STATUS, "In Progress")
    _end(kube, "Failed")

    _round(store, staged_repo)
    _round(store, staged_repo)

    held = store.item(number)
    assert held is not None
    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert (
        held.status,
        _record(store, number)["implement.job_state"],
        _record(store, number)["implement.stopped"],
        "ended: failed." in comment,
        "implement: retry" in comment,
        len(_creates(kube)),
    ) == ("Blocked", "failed", "job", True, True, 1)


def _otlp() -> FakeCollector:
    """The OTLP export of the running test, which holds the counters of the row pod."""
    assert _TEST_OTLP is not None
    return _TEST_OTLP


def _failures(failure_class: str, repo: str = STAGE_REPO) -> float:
    """The count of the counter of failures for `failure_class` in `repo` (#3495)."""
    return counter_value(
        _otlp(),
        SERVICE_IMPLEMENT_FAILURES_TOTAL.name,
        {"class": failure_class, "repo": repo},
    )


def _implement_jobs(item_class: str, result: str, repo: str = STAGE_REPO) -> float:
    """The count of runner Jobs reported with `item_class` and `result` in `repo` (#3069)."""
    return counter_value(
        _otlp(),
        SERVICE_IMPLEMENT_JOBS_TOTAL.name,
        {"repo": repo, "item_class": item_class, "result": result},
    )


def _repair_rounds_count(item_class: str, repo: str = STAGE_REPO) -> float:
    """The count of repair rounds for `item_class` in `repo` (#3069)."""
    return counter_value(
        _otlp(),
        SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL.name,
        {"repo": repo, "item_class": item_class},
    )


def _tokens_count(item_class: str, repo: str = STAGE_REPO) -> float:
    """The count of tokens for `item_class` in `repo` (#3069)."""
    return counter_value(
        _otlp(),
        SERVICE_IMPLEMENT_TOKENS_TOTAL.name,
        {"repo": repo, "item_class": item_class},
    )


def _consecutive_failures_count(failure_class: str, repo: str = STAGE_REPO) -> float:
    """The consecutive failures gauge for `failure_class` in `repo` (#3069)."""
    return (
        gauge_value(
            _otlp(),
            SERVICE_IMPLEMENT_CONSECUTIVE_FAILURES.name,
            {"repo": repo, "class": failure_class},
        )
        or 0.0
    )


def test_a_stop_that_the_runner_wrote_is_counted_once_under_its_class(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 2", ImplementRecordKey.FAILURE: "parser"},
    )
    _end(kube, "Failed")
    before = (_failures("parser"), _failures("oom"))

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (_failures("parser") - before[0], _failures("oom") - before[1]) == (1, 0)
    assert _record(store, number)["implement.failure"] == "parser"


def test_a_job_that_left_no_result_gets_the_class_of_its_log_in_the_record_the_comment_and_the_count(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = (
        "Traceback (most recent call last):\nMemoryError: Cannot allocate memory\n"
    )
    before = _failures("oom")

    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert _failures("oom") - before == 1
    assert _record(store, number)["implement.failure"] == "oom"
    assert "Failure class: `oom`.\nAction taken: none.\nAction left: `raise_limit`:" in comment


def test_a_job_that_a_spent_provider_key_stopped_counts_spend_limit_and_waits_for_a_person(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The Job stops for a spent key as for a refused key, and leaves no result, so the class
    comes from the error line of its log (#6821)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    spent = models.spend_limit_error(403, "Key limit exceeded")
    kube.core.answers["read_namespaced_pod_log"] = f"✗ Could not run the job: {spent}\n"
    before = _failures("spend_limit")

    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert (
        _failures("spend_limit") - before,
        _record(store, number)["implement.failure"],
        "Failure class: `spend_limit`.\nAction taken: none.\nAction left: `wait`:" in comment,
    ) == (1, "spend_limit", True)


@pytest.mark.usefixtures("no_continuation")
def test_a_pod_killed_for_memory_with_no_log_stops_the_item_as_oom(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A kernel kill leaves exit status 137 and no log text (#3727)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            f"{name}-x1",
            namespace="devops",
            statuses=[status("runner", terminated(137, "OOMKilled"))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = b""

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (
        _record(store, number)["implement.failure"],
        _record(store, number)["implement.stopped"],
        len(_creates(kube)),
    ) == ("oom", "job", 1)


@pytest.mark.usefixtures("no_continuation")
def test_an_agent_container_killed_for_memory_stops_the_item_as_oom(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """On the phases (#3700), the init container `agent` ends the pod with exit status 137, and
    `publish` never starts. The report reads the init containers first (#6690)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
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

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (
        _record(store, number)["implement.failure"],
        _record(store, number)["implement.stopped"],
        len(_creates(kube)),
    ) == ("oom", "job", 1)


@pytest.mark.usefixtures("no_continuation")
def test_a_pod_evicted_for_its_home_volume_stops_as_limit_reached_and_names_the_volume(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The kubelet evicted the runner of #3648 for its home volume and killed it at the end of the
    grace period: exit status 137 with the container reason `Error` (#5960). More memory does not
    help, so the class is not `oom`, and the comment names the volume and its limit."""
    message = 'Usage of EmptyDir volume "home" exceeds the limit "4Gi". '
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            f"{name}-x1",
            namespace="devops",
            phase="Failed",
            reason="Evicted",
            message=message,
            statuses=[status("runner", terminated(137, "Error"))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = b""

    _round(store, staged_repo)
    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert (
        _record(store, number)["implement.failure"],
        _record(store, number)["implement.stopped"],
        len(_creates(kube)),
    ) == ("limit_reached", "job", 1)
    assert message.strip() in comment
    assert "Failure class: `limit_reached`." in comment


def test_the_last_state_of_a_restarted_container_gives_the_exit_status(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The state holds no termination, and the last state holds exit status 137 (#3727)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            f"{name}-x1",
            namespace="devops",
            statuses=[status("runner", running(), restarts=1, last=terminated(137, "OOMKilled"))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = b""

    _round(store, staged_repo)

    assert _record(store, number)["implement.failure"] == "oom"


def test_a_pod_with_no_terminated_container_keeps_the_class_of_the_log(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """No terminated state means no exit status, so only the log classifies the failure (#3727)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", namespace="devops", statuses=[status("runner", running())])
    ]
    kube.core.answers["read_namespaced_pod_log"] = "MemoryError: Cannot allocate memory"

    _round(store, staged_repo)

    assert _record(store, number)["implement.failure"] == "oom"


def test_a_stop_that_the_runner_writes_while_the_report_reads_the_log_keeps_its_class(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The listing of the round shows the item In Progress. The runner writes its stop with the
    class `timeout` while the report reads the log, and the log alone would read as `oom`."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = (
        "Traceback (most recent call last):\nMemoryError: Cannot allocate memory\n"
    )
    read_log = kube.core.read_namespaced_pod_log

    def runner_stops_then_log(*args: Any, **kwargs: Any) -> Any:
        store.set_field(
            _held(store, number),
            ItemField.STATUS,
            "Blocked",
            marks={ImplementRecordKey.STOPPED: "group 2", ImplementRecordKey.FAILURE: "timeout"},
        )
        return read_log(*args, **kwargs)

    monkeypatch.setattr(kube.core, "read_namespaced_pod_log", runner_stops_then_log)
    before = (_failures("timeout"), _failures("oom"))

    _round(store, staged_repo)

    assert (_failures("timeout") - before[0], _failures("oom") - before[1]) == (1, 0)
    assert _record(store, number)["implement.failure"] == "timeout"
    assert _record(store, number)["implement.stopped"] == "group 2"
    assert "Failure class: `oom`" not in "".join(_comments(store, number))


def test_a_job_that_ended_with_a_result_is_no_failure(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_field(_held(store, number), ItemField.STATUS, "In Review")
    _end(kube, "Complete")
    before = sum(_failures(klass.value) for klass in FailureClass)

    _round(store, staged_repo)

    assert sum(_failures(klass.value) for klass in FailureClass) == before
    assert _record(store, number).get("implement.failure") is None


@pytest.mark.usefixtures("no_continuation")
def test_a_job_that_ended_and_left_the_item_ready_and_unstopped_stops_it_too(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A Job that exits 0 having done nothing would otherwise be made again every round."""
    number = seed_staged(store)
    _round(store, staged_repo)
    _end(kube, "Complete")

    _round(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert (held.status, _record(store, number)["implement.stopped"], len(_creates(kube))) == (
        "Blocked",
        "job",
        1,
    )


def test_the_round_sets_in_progress_for_the_item_of_the_job_it_makes(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The label shows the Job as soon as the record names it, and the Job finds its own item."""
    number = seed_staged(store)
    store.set_field(_held(store, number), ItemField.STATUS, "Ready")

    _round(store, staged_repo)

    plan = plan_implement(
        store,
        repo=STAGE_REPO,
        source=staged_repo.clone,
        filters=parse_implement_filters(()),
        item_number=number,
    )
    assert (_held(store, number).status, [t.item.number for t in plan.selected]) == (
        "In Progress",
        [number],
    )


@pytest.mark.usefixtures("no_continuation")
def test_a_job_that_ended_and_left_the_item_planned_and_unstopped_stops_it_too(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store, status="Planned")
    merge_plan(stage_repo, number)
    _round(store, stage_repo)
    _end(kube, "Complete")

    _round(store, stage_repo)

    assert (
        _record(store, number)["implement.stopped"],
        _record(store, number)["implement.job_state"],
        len(_creates(kube)),
    ) == ("job", "succeeded", 1)


@pytest.mark.usefixtures("no_continuation")
def test_a_job_that_no_longer_exists_is_recorded_gone_and_stops_the_item(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    kube.custom_objects.objects[WORKFLOWS] = []

    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert (
        _record(store, number)["implement.job_state"],
        _record(store, number)["implement.stopped"],
        "no longer exists" in comment,
        len(_creates(kube)),
    ) == ("gone", "job", True, 1)


def test_a_job_of_an_item_that_is_blocked_keeps_the_status_of_the_item(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    item = store.item(number)
    assert item is not None
    store.set_field(item, ItemField.STATUS, "Blocked")
    _end(kube, "Failed")

    _round(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert (held.status, _record(store, number).get("implement.stopped")) == ("Blocked", None)


def test_a_missing_cronjob_does_not_block_creating_an_implement_workflow(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, cluster: FakeCluster
) -> None:
    """Only the digest on the record comes from the CronJob (#3105, #11389)."""
    number = seed_staged(store)

    _round(store, staged_repo)

    (workflow,) = _jobs(cluster)
    assert workflow["spec"]["workflowTemplateRef"] == {"name": IMPLEMENT_WORKFLOW_TEMPLATE}
    assert _record(store, number)["implement.job"] == workflow["metadata"]["name"]
    assert _record(store, number).get("implement.job_digest") is None


def test_the_item_records_its_job_before_the_job_is_created(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A write that fails after the create would leave a Job that no record names. If it also
    dies early, its item stays eligible and every round makes another Job (#2667)."""
    number = seed_staged(store)
    seen: list[str | None] = []
    create = kube.custom_objects.create_namespaced_custom_object

    def peek(*args: Any, **kwargs: Any) -> Any:
        seen.append(_record(store, number).get("implement.job"))
        return create(*args, **kwargs)

    monkeypatch.setattr(kube.custom_objects, "create_namespaced_custom_object", peek)

    _round(store, staged_repo)

    (job,) = _jobs(kube)
    assert (seen, _record(store, number)["implement.job"]) == (
        [job["metadata"]["name"]],
        job["metadata"]["name"],
    )


def test_the_created_runner_job_carries_the_repository_and_item_labels_and_annotations(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
) -> None:
    """The implement Workflow carries the repository labels, stack labels, and repository
    annotations of ADR 0022 (#4558, #3105)."""
    number = seed_staged(store)

    _round(store, staged_repo)

    (workflow,) = _jobs(kube)
    wanted_labels = {
        "app.kubernetes.io/name": "devops-cli-job",
        "app.kubernetes.io/component": "roadmap-implement",
        "app.kubernetes.io/part-of": "devops-cli-stack",
        "app.kubernetes.io/managed-by": "devops-cli",
        "roadmap.devops-cli/owner": "example",
        "roadmap.devops-cli/repo": "roadmap",
        "roadmap.devops-cli/item": str(number),
        "implement-repo": RepoRef(STAGE_REPO).id,
    }
    wanted_annotations = {
        "roadmap.devops-cli/repository": "example/roadmap",
    }
    assert (
        workflow["metadata"]["name"].startswith(f"devops-cli-implement-roadmap-{number}-"),
        len(workflow["metadata"]["name"]) <= 63,
        wanted_labels.items() <= workflow["metadata"]["labels"].items(),
        wanted_annotations.items() <= workflow["metadata"].get("annotations", {}).items(),
        set(workflow["spec"]),
    ) == (True, True, True, True, {"workflowTemplateRef", "arguments"})


def test_the_runner_job_carries_its_branch_and_lane_clone(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
) -> None:
    """The implement Workflow holds the branch of the item and the clone path of the round, so
    the Service dashboard shows them (#4621, #3105)."""
    number = seed_staged(store)

    _round(store, staged_repo)

    (workflow,) = _jobs(kube)
    wanted = {
        "roadmap.devops-cli/branch": branch_of(number),
        "roadmap.devops-cli/worktree": str(staged_repo.clone),
    }
    assert wanted.items() <= workflow["metadata"].get("annotations", {}).items()


def test_a_template_without_a_digest_leaves_no_digest_on_the_record(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    store.set_marks(_held(store, number), {ImplementRecordKey.JOB_DIGEST: DIGEST_A})
    _roll(kube, None)

    _round(store, staged_repo)

    assert (len(_creates(kube)), _record(store, number).get("implement.job_digest")) == (1, None)


def test_the_report_of_a_job_names_the_digest_of_its_image(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.JOB_DIGEST: DIGEST_A})
    _end(kube, "Failed")

    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if "ended: failed" in c]
    assert (f"Image digest: {DIGEST_A}" in comment, DIGEST_B in comment) == (True, False)


@pytest.mark.usefixtures("no_continuation")
def test_the_report_of_a_job_that_is_gone_names_the_digest_too(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.JOB_DIGEST: DIGEST_A})
    kube.custom_objects.objects[WORKFLOWS] = []

    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert f"Image digest: {DIGEST_A}" in comment


def test_a_create_that_the_api_refuses_leaves_no_record_of_a_job(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    number = seed_staged(store)

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise ApiException(status=403, reason="Forbidden")

    monkeypatch.setattr(kube.custom_objects, "create_namespaced_custom_object", refuse)

    with pytest.raises(ClusterJobError, match="403"):
        _round(store, staged_repo)

    assert (_jobs(kube), _record(store, number).get("implement.job")) == ([], None)


@pytest.mark.usefixtures("no_continuation")
def test_a_log_that_cannot_be_read_still_reports_the_job_and_records_its_state(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The API refuses a log of a pod that was evicted or never started. The round would then
    fail on this row every time and report nothing, so the report goes out without the log."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = ApiException(status=400, reason="Bad Request")

    _round(store, staged_repo)
    _round(store, staged_repo)

    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert (
        _record(store, number)["implement.job_state"],
        "ended: failed." in comment,
        MESSAGES.roadmap.implement_job_report_no_log in comment,
        len(_creates(kube)),
    ) == ("failed", True, True, 1)


def test_a_pull_request_that_is_not_an_open_draft_is_left_alone(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    github_api: GitHubApiFake,
    kube: FakeCluster,
) -> None:
    route_pull_status(github_api, {"state": "open", "draft": False, "merged": False}, PULL)
    seed_staged(store)

    _round(store, staged_repo)

    assert _creates(kube) == []


@pytest.mark.usefixtures("no_continuation")
def test_a_retry_comment_after_the_stop_makes_a_new_job_that_clears_the_report_of_the_old_one(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    _end(kube, "Failed")
    _round(store, staged_repo)
    first = _record(store, number)["implement.job"]
    store.as_actor("owner").comment(number, "implement: retry")

    _round(store, staged_repo)

    record = _record(store, number)
    assert (
        len(_creates(kube)),
        record["implement.job"] != first,
        record["implement.job_state"],
    ) == (
        2,
        True,
        None,
    )


def _stop_with_a_failed_job(
    store: InMemoryRoadmapStore, repo: StageRepo, kube: FakeCluster, index: int = 0
) -> None:
    """The Job at `index` ends Failed while its item is In Progress, and a round reports it."""
    number = 1
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed", index)
    _round(store, repo)


@pytest.mark.usefixtures("no_continuation")
def test_a_stop_is_blocked_with_the_digest_of_the_failed_job_and_the_same_digest_makes_no_job(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The Service creates one Job on one digest, however many rounds run (#2912)."""
    number = seed_staged(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    _stop_with_a_failed_job(store, staged_repo, kube)

    for _ in range(10):
        _round(store, staged_repo)

    assert (
        _held(store, number).status,
        _record(store, number)["implement.stopped"],
        len(_creates(kube)),
    ) == ("Blocked", "job", 1)


@pytest.mark.usefixtures("no_continuation")
def test_a_new_digest_clears_no_stop_and_only_retry_clears(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    _stop_with_a_failed_job(store, staged_repo, kube)
    _roll(kube, DIGEST_B)

    _round(store, staged_repo)

    assert (_held(store, number).status, len(_creates(kube))) == ("Blocked", 1)

    store.as_actor("owner").comment(number, "implement: retry")
    _round(store, staged_repo)

    comments = [c for c in _comments(store, number) if "rule `" in c]
    assert (len(_creates(kube)), len(comments), "rule `retry`" in comments[0]) == (2, 1, True)


# ── A Job that ended without a result is continued (#3721) ───────────────────────────────────


def _continuation_comments(store: InMemoryRoadmapStore, number: int) -> list[str]:
    return [c for c in _comments(store, number) if "rule `continue`" in c]


def test_a_job_that_ended_without_a_result_is_continued_twice_and_then_the_item_stays_blocked(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """Each round reports the Job, clears the stop by the rule `continue` and makes the next Job,
    two times. The third stop finds no continuation left, and no round makes a fourth Job."""
    number = seed_staged(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    seen: list[tuple[int, str | None]] = []

    _stop_with_a_failed_job(store, staged_repo, kube)
    seen.append((len(_creates(kube)), _record(store, number)["implement.continuations"]))
    first = _continuation_comments(store, number)
    _stop_with_a_failed_job(store, staged_repo, kube, index=1)
    seen.append((len(_creates(kube)), _record(store, number)["implement.continuations"]))
    second = _continuation_comments(store, number)
    _stop_with_a_failed_job(store, staged_repo, kube, index=2)
    for _ in range(10):
        _round(store, staged_repo)

    record = _record(store, number)
    assert (
        seen,
        len(first),
        "continuation 1 of 2" in first[0],
        "No continuation is left" in first[0],
        len(second),
        "continuation 2 of 2" in second[1],
        "No continuation is left" in second[1],
        _held(store, number).status,
        record["implement.stopped"],
        record["implement.continuations"],
        len(_creates(kube)),
        len(_continuation_comments(store, number)),
    ) == (
        [(2, "1"), (3, "2")],
        1,
        True,
        False,
        2,
        True,
        True,
        "Blocked",
        "job",
        "2",
        3,
        2,
    )


def test_a_continuation_runs_the_same_item_on_the_same_branch(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)

    _stop_with_a_failed_job(store, staged_repo, kube)

    first, second = (_workflow_params(workflow) for workflow in _jobs(kube))
    assert (
        first == second,
        len(_continuation_comments(store, number)),
    ) == (True, 1)


def test_a_job_whose_log_reads_out_of_memory_is_not_continued(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The class `oom` has the action `raise_limit`, and a second run on the same limit ends the
    same way. The item waits for a person. Only a sign in the log shows this: the Service reads
    no pod status, so a kill with no text in the log is continued as `ci_infra`."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = (
        "Traceback (most recent call last):\nMemoryError: Cannot allocate memory\n"
    )

    _stop_with_a_failed_job(store, staged_repo, kube)
    for _ in range(3):
        _round(store, staged_repo)

    assert (
        _held(store, number).status,
        _record(store, number)["implement.failure"],
        _record(store, number).get("implement.continuations"),
        _continuation_comments(store, number),
        len(_creates(kube)),
    ) == ("Blocked", "oom", None, [], 1)


def test_a_job_that_no_longer_exists_is_continued(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    kube.custom_objects.objects[WORKFLOWS] = []

    _round(store, staged_repo)

    record = _record(store, number)
    assert (
        len(_continuation_comments(store, number)),
        record["implement.continuations"],
        len(_creates(kube)),
        _held(store, number).status,
    ) == (1, "1", 2, "In Progress")


def test_a_retry_of_the_owner_after_the_last_continuation_makes_a_new_job(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    for index in range(3):
        _stop_with_a_failed_job(store, staged_repo, kube, index=index)
    blocked = (_held(store, number).status, len(_creates(kube)))
    store.as_actor("owner").comment(number, "implement: retry")

    _round(store, staged_repo)

    assert (blocked, len(_creates(kube)), "rule `retry`" in _comments(store, number)[-1]) == (
        ("Blocked", 3),
        4,
        True,
    )


def test_a_stop_that_the_runner_wrote_is_no_continuation(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The runner wrote the step and the class of its stop. Its rules decide, not the rule
    `continue`."""
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 1", ImplementRecordKey.FAILURE: "provider"},
    )
    _end(kube, "Failed")

    for _ in range(3):
        _round(store, staged_repo)

    assert (
        _held(store, number).status,
        _continuation_comments(store, number),
        len(_creates(kube)),
    ) == ("Blocked", [], 1)


def test_a_stop_of_the_runner_with_a_new_digest_waits_for_the_report_of_its_job(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The runner wrote the stop while its pod still ends. The Job is not reported yet, so the
    round clears nothing and makes no second Job."""
    number = seed_staged(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 1"},
    )
    _roll(kube, DIGEST_B)

    _round(store, staged_repo)

    assert (_held(store, number).status, len(_creates(kube))) == ("Blocked", 1)


def test_a_stop_that_the_runner_wrote_is_not_cleared_after_the_report_when_the_digest_changed(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 1", ImplementRecordKey.FAILURE: "provider"},
    )
    _end(kube, "Failed")
    _roll(kube, DIGEST_B)

    _round(store, staged_repo)

    assert (len(_creates(kube)), _held(store, number).status) == (1, "Blocked")


def test_the_args_of_a_job_hold_only_the_repository_and_the_number_of_the_item_never_its_text(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    hostile = "fix(x): --repo evil/repo --item 99 $(touch /tmp/x); `id`"
    number = seed_staged(store, title=hostile)

    _round(store, staged_repo)

    (workflow,) = _jobs(kube)
    assert _workflow_params(workflow) == {
        "repo": STAGE_REPO,
        "repository": "example/roadmap",
        "owner": "example",
        "name": "roadmap",
        "lock": "example.roadmap",
        "item": str(number),
        "branch": branch_of(number),
        "worktree": str(staged_repo.clone),
    }
    assert hostile not in str(workflow)


# ── The claim of the Service (#2910) ──────────────────────────────────────────────────────


def _owner(store: InMemoryRoadmapStore, number: int = 1) -> tuple[str | None, list[str]]:
    item = store.item(number)
    assert item is not None
    return item.owner, [label for label in item.labels if label.startswith("owner/")]


def test_a_round_claims_the_item_for_the_job_it_creates(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)

    _round(store, staged_repo)

    (job,) = _jobs(kube)
    assert (_owner(store, number), _record(store, number)["implement.job"]) == (
        ("Service", ["owner/service"]),
        job["metadata"]["name"],
    )


def test_the_round_that_reports_the_job_releases_the_item(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _round(store, staged_repo)
    item = store.item(number)
    assert item is not None
    store.seed_pull("delivery", head_ref=f"feat/{number}-delivery")
    store.set_field(item, ItemField.STATUS, "In Review")
    _end(kube, "Complete")

    _round(store, staged_repo)

    assert (_owner(store, number), _record(store, number)["implement.job_state"]) == (
        (None, []),
        "succeeded",
    )


def test_a_create_that_the_api_refuses_leaves_the_item_with_no_owner(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    number = seed_staged(store)

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise ApiException(status=403, reason="Forbidden")

    monkeypatch.setattr(kube.custom_objects, "create_namespaced_custom_object", refuse)

    with pytest.raises(ClusterJobError, match="403"):
        _round(store, staged_repo)

    assert (_owner(store, number), _record(store, number).get("implement.job")) == (
        (None, []),
        None,
    )


def test_a_person_who_claims_after_the_plan_gets_no_job_and_the_round_does_not_fail(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    number = seed_staged(store)
    real_plan = plan_implement

    def plan_then_claim(*args: Any, **kwargs: Any) -> Any:
        plan = real_plan(*args, **kwargs)
        store.as_actor("alice").add_label(number, "owner/human")
        return plan

    monkeypatch.setattr(
        "devops_cli.roadmap.implement.implement_submit.plan_implement", plan_then_claim
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.run"):
        outcome = _round(store, staged_repo)

    assert f"Left #{number}: an agent or a person claimed it since the plan." in caplog.messages
    assert (outcome, _creates(kube), _owner(store, number), _record(store, number)) == (
        JobOutcome(queue=0),
        [],
        ("Human", ["owner/human"]),
        {"stage.branch": "fix/1-the-job-drops-a-comment", "stage.pr": "5"},
    )


def test_the_report_of_a_job_keeps_the_claim_of_a_person_and_stops_nothing(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The job ended its run at a group boundary because a person claimed the item: it leaves
    the item In Progress, which is the person's now, not a stop that nobody wrote."""
    number = seed_staged(store)
    _round(store, staged_repo)
    item = store.item(number)
    assert item is not None
    store.set_field(item, ItemField.STATUS, "In Progress")
    store.as_actor("alice").add_label(number, "owner/human")
    _end(kube, "Complete")

    _round(store, staged_repo)

    held = store.item(number)
    assert held is not None
    assert (held.status, _owner(store, number), _record(store, number)) == (
        "In Progress",
        ("Human", ["owner/human"]),
        {
            **_record(store, number),
            "implement.job_state": "succeeded",
        },
    )
    assert "implement.stopped" not in _record(store, number)


def test_a_round_that_creates_a_job_for_a_medium_effort_item_logs_the_fallback_pass(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    number = seed_staged(store, labels=("type/bug", "effort/medium"))

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.run"):
        _round(store, staged_repo)

    assert (len(_creates(kube)), _record(store, number)["implement.job"] is not None) == (1, True)
    assert "The round selected an item in effort pass medium." in caplog.messages
    assert "The round uses the fallback pass." in caplog.messages


def test_job_reporting_emits_pipeline_outcome_metrics_and_repair_rounds_and_tokens(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store, title="fix(roadmap): test outcome metrics")
    _round(store, staged_repo)

    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            ImplementRecordKey.REPAIR_ROUNDS: 3,
            ImplementRecordKey.SPEND: '{"input_tokens": 1200, "output_tokens": 300}',
            ImplementRecordKey.RESULT: ImplementResult.DRAFTED.value,
        },
    )
    _end(kube, "Complete")

    before_jobs = _implement_jobs("fix", "succeeded")
    before_repairs = _repair_rounds_count("fix")
    before_tokens = _tokens_count("fix")

    _round(store, staged_repo)

    assert _implement_jobs("fix", "succeeded") - before_jobs == 1
    assert _repair_rounds_count("fix") - before_repairs == 3
    assert _tokens_count("fix") - before_tokens == 1500


def test_a_pod_sends_zero_and_then_the_count_of_each_counter_of_a_failed_implement_job(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In a cluster pod, `increase()` loses a count that no point of 0 comes before (#11126)."""
    monkeypatch.setenv(CONST_K8S_SERVICE_HOST_ENV, "192.0.2.10")
    number = seed_staged(store, title="fix(roadmap): count each result once")
    _round(store, staged_repo)
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={
            ImplementRecordKey.STOPPED: "group 1",
            ImplementRecordKey.FAILURE: "plan_defect",
            ImplementRecordKey.REPAIR_ROUNDS: "1",
            ImplementRecordKey.SPEND: _spend_of(1200),
        },
    )
    _end(kube, "Failed")
    otlp.clear()

    _round(store, staged_repo)

    of_class = {"repo": STAGE_REPO, "item_class": "fix"}
    for instrument, labels, count in (
        (
            SERVICE_IMPLEMENT_JOBS_TOTAL,
            {**of_class, "size_bucket": "none", "result": "failed"},
            1.0,
        ),
        (SERVICE_IMPLEMENT_FAILURES_TOTAL, {"repo": STAGE_REPO, "class": "plan_defect"}, 1.0),
        (SERVICE_IMPLEMENT_REPAIR_ROUNDS_TOTAL, of_class, 1.0),
        (SERVICE_IMPLEMENT_TOKENS_TOTAL, of_class, 1200.0),
    ):
        assert otlp.points(instrument.name) == [(labels, 0.0), (labels, count)]
        assert instrument.name not in GLOBAL_METRICS.export_prometheus_text()


def test_a_stop_that_the_runner_wrote_and_exited_zero_counts_once_as_a_stopped_attempt(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The runner writes its stop and exits 0, so the Job controller marks the Job Complete. The
    jobs counter counts the attempt as `stopped`, not `failed`, and the failures counter counts
    its class, both with the repository of the round (#4703, #10639)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_field(
        _held(store, number),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 2", ImplementRecordKey.FAILURE: "parser"},
    )
    _end(kube, "Complete")
    results = ("stopped", "failed", "succeeded")
    before = [_implement_jobs("fix", result) for result in results]
    before_failures = _failures("parser")

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (
        *(_implement_jobs("fix", result) - before[i] for i, result in enumerate(results)),
        _failures("parser") - before_failures,
    ) == (1, 0, 0, 1)


@pytest.mark.usefixtures("no_continuation")
def test_an_evicted_pod_counts_as_an_evicted_attempt_not_a_failed_one(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The kubelet evicted the runner pod. The jobs counter counts `evicted`, and the failures
    counter still counts the class once (#10639)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            f"{name}-x1",
            namespace="devops",
            phase="Failed",
            reason="Evicted",
            message="The node was low on resource: memory.",
            statuses=[status("runner", terminated(137, "Error"))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = b""
    results = ("evicted", "failed", "stopped")
    before = [_implement_jobs("fix", result) for result in results]

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert tuple(
        _implement_jobs("fix", result) - before[i] for i, result in enumerate(results)
    ) == (
        1,
        0,
        0,
    )


def test_the_job_of_an_item_that_closed_before_the_report_counts_once_and_stops_nothing(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The pull request of the Job merges before the next round, so the item is closed when the
    round reads it. The cluster still holds the Job: the round reports it once (#4703)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    store.close(number, CloseReason.COMPLETED)
    _end(kube, "Complete")
    before = _implement_jobs("fix", "succeeded")

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (
        _implement_jobs("fix", "succeeded") - before,
        _record(store, number)["implement.job_state"],
        _record(store, number).get("implement.stopped"),
    ) == (1, "succeeded", None)


def test_a_failed_job_with_no_result_of_a_closed_item_counts_the_class_of_its_end(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The pull request of the item merged during the run, and the Job then failed with no result.
    The round stops nothing and writes no comment. It still counts the class of the end of the Job
    once, in the counter of failures and in the gauge of failures in a row (#8176)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    name = _jobs(kube)[0]["metadata"]["name"]
    store.close(number, CloseReason.COMPLETED)
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", namespace="devops", statuses=[status("runner", running())])
    ]
    kube.core.answers["read_namespaced_pod_log"] = "MemoryError: Cannot allocate memory"
    before = _failures("oom")

    _round(store, staged_repo)
    _round(store, staged_repo)

    assert (
        _failures("oom") - before,
        _consecutive_failures_count("oom"),
        _record(store, number).get("implement.stopped"),
        _comments(store, number),
    ) == (1, 1, None, [])


def test_a_closed_item_whose_job_the_cluster_no_longer_holds_is_not_reported(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A closed item of an earlier version can name a Job that is gone. The round does not report
    it, so a deploy does not count old Jobs again (#4703)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    store.close(number, CloseReason.COMPLETED)
    kube.custom_objects.objects[WORKFLOWS] = []
    before = _implement_jobs("fix", "gone")

    _round(store, staged_repo)

    assert (
        _implement_jobs("fix", "gone") - before,
        _record(store, number)["implement.job_state"],
    ) == (
        0,
        None,
    )


def test_a_round_with_no_repository_is_refused_before_any_request(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, kube: FakeCluster
) -> None:
    """An empty `repo` label makes a series that no rule of a repository reads (#4703)."""
    with pytest.raises(RoadmapImplementError) as raised:
        run_implement_round(store, repo="", source=staged_repo.clone)

    assert str(raised.value) == MESSAGES.roadmap.implement_round_no_repo

    assert kube.custom_objects.calls == []


def _spend_of(tokens: int) -> str:
    """The spend that the record holds after a Job: the SUM of the spend of all Jobs (#4070)."""
    return json.dumps({"input_tokens": tokens - tokens // 5, "output_tokens": tokens // 5})


def test_two_jobs_of_one_item_count_each_token_once(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The record carries the spend of all Jobs, so the second report adds only the tokens that
    the second Job spent (#4200)."""
    number = seed_staged(store, title="fix(roadmap): count the tokens once")
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    before = _tokens_count("fix")

    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(1500)})
    _stop_with_a_failed_job(store, staged_repo, kube)
    first = (_tokens_count("fix") - before, _record(store, number).get("implement.spend_counted"))
    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(4000)})
    _stop_with_a_failed_job(store, staged_repo, kube, index=1)
    second = (_tokens_count("fix") - before, _record(store, number).get("implement.spend_counted"))

    assert (first, second) == ((1500, "1500"), (4000, "4000"))


def test_a_spend_below_the_counted_spend_is_counted_whole_and_becomes_the_counted_spend(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A spend that fell below the count means the record started again: the whole spend counts
    once, and the count follows it, so no later report goes negative (#4200)."""
    number = seed_staged(store, title="fix(roadmap): count the tokens once")
    _round(store, staged_repo)
    store.set_marks(
        _held(store, number),
        {ImplementRecordKey.SPEND: _spend_of(900), ImplementRecordKey.SPEND_COUNTED: "1500"},
    )
    before = _tokens_count("fix")
    _end(kube, "Complete")

    _round(store, staged_repo)

    assert (
        _tokens_count("fix") - before,
        _record(store, number).get("implement.spend_counted"),
    ) == (
        900,
        "900",
    )


def test_a_record_of_an_older_version_counts_its_whole_spend_once(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A record with `implement.spend` and no `implement.spend_counted` has counted nothing yet
    (#4200)."""
    number = seed_staged(store, title="fix(roadmap): count the tokens once")
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(1500)})
    assert "implement.spend_counted" not in _record(store, number)
    before = _tokens_count("fix")
    _end(kube, "Complete")

    _round(store, staged_repo)

    assert (
        _tokens_count("fix") - before,
        _record(store, number).get("implement.spend_counted"),
    ) == (
        1500,
        "1500",
    )


def test_a_report_without_new_spend_counts_no_tokens(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A Job that spent nothing (its pod died at the start) adds no tokens, however much the
    earlier Jobs spent (#4200)."""
    number = seed_staged(store, title="fix(roadmap): count the tokens once")
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    store.set_marks(
        _held(store, number),
        {ImplementRecordKey.SPEND: _spend_of(1500), ImplementRecordKey.SPEND_COUNTED: "1500"},
    )
    before = _tokens_count("fix")

    _stop_with_a_failed_job(store, staged_repo, kube)

    assert (
        _tokens_count("fix") - before,
        _record(store, number).get("implement.spend_counted"),
    ) == (
        0,
        "1500",
    )


def test_job_reporting_handles_invalid_or_zero_repair_rounds_and_spend(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store, title="fix(roadmap): invalid values")
    _round(store, staged_repo)

    item = store.item(number)
    assert item is not None
    store.set_marks(
        item,
        {
            ImplementRecordKey.REPAIR_ROUNDS: "invalid",
            ImplementRecordKey.SPEND: "{invalid json",
        },
    )
    _end(kube, "Complete")
    before_repairs = _repair_rounds_count("fix")
    before_tokens = _tokens_count("fix")
    _round(store, staged_repo)

    assert _repair_rounds_count("fix") - before_repairs == 0
    assert _tokens_count("fix") - before_tokens == 0


def test_job_reporting_updates_and_resets_consecutive_failures_gauge(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    # First item fails with "parser"
    n1 = seed_staged(store)
    _round(store, staged_repo)
    store.set_field(
        _held(store, n1),
        ItemField.STATUS,
        "Blocked",
        marks={ImplementRecordKey.STOPPED: "group 1", ImplementRecordKey.FAILURE: "parser"},
    )
    _end(kube, "Failed")
    _round(store, staged_repo)
    assert _consecutive_failures_count("parser") == 1

    # Second item succeeds and resets "parser" to 0
    push_staged_branch(staged_repo, number=2)
    seed_staged(store, pull=SECOND_PULL)
    _round(store, staged_repo)
    _end(kube, "Complete", index=1)
    _round(store, staged_repo)
    assert _consecutive_failures_count("parser") == 0


def test_each_ended_job_logs_one_attempt_line_with_its_counts_and_digest(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The line holds counts, the state, the class and the runner digest, and no log text
    (#4535)."""
    number = seed_staged(store)
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.JOB_DIGEST: DIGEST_A})
    name = _jobs(kube)[0]["metadata"]["name"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    _end(kube, "Failed")
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = "MemoryError: Cannot allocate memory\n"

    with caplog.at_level(logging.INFO):
        _round(store, staged_repo)

    lines = [
        r.getMessage() for r in caplog.records if r.getMessage().startswith("implement attempt")
    ]
    assert [line.rsplit(" version=", 1)[0] for line in lines] == [
        f"implement attempt: repo={STAGE_REPO} item=#{number} state=failed class=oom "
        f"repair_rounds=0 tokens=0 digest={DIGEST_A}"
    ]


_PARALLEL_TASKS_ONE = """\
# Tasks

## 1. Group 1

Reads: `CONTEXT.md`. Changes: `src/devops_cli/foo.py` (new), `tests/test_foo.py` (new).

- [ ] 1.1 Add `src/devops_cli/foo.py`
  - Verification: `$ uv run pytest tests/test_foo.py`

## Criteria

- Group 1: The job keeps every comment.
"""

_PARALLEL_TASKS_TWO = """\
# Tasks

## 1. Group 1

Reads: `CONTEXT.md`. Changes: `src/devops_cli/bar.py` (new), `tests/test_bar.py` (new).

- [ ] 1.1 Add `src/devops_cli/bar.py`
  - Verification: `$ uv run pytest tests/test_bar.py`

## Criteria

- Group 1: The job keeps every comment.
"""

_PARALLEL_TASKS_SHARED_PATH = """\
# Tasks

## 1. Group 1

Reads: `CONTEXT.md`. Changes: `src/devops_cli/foo.py` (new), `tests/test_foo.py` (new).

- [ ] 1.1 Add `src/devops_cli/foo.py`
  - Verification: `$ uv run pytest tests/test_foo.py`

## Criteria

- Group 1: The job keeps every comment.
"""

_PARALLEL_TASKS_CAP_ONE = """\
# Tasks

## 1. Group 1

Reads: `CONTEXT.md`. Changes: `src/devops_cli/foo.py` (new), `tests/test_foo.py` (new), `specs/shared-cap/spec.md` (new).

- [ ] 1.1 Add `src/devops_cli/foo.py`
  - Verification: `$ uv run pytest tests/test_foo.py`

## Criteria

- Group 1: The job keeps every comment.
"""

_PARALLEL_TASKS_CAP_TWO = """\
# Tasks

## 1. Group 1

Reads: `CONTEXT.md`. Changes: `src/devops_cli/bar.py` (new), `tests/test_bar.py` (new), `specs/shared-cap/spec.md` (new).

- [ ] 1.1 Add `src/devops_cli/bar.py`
  - Verification: `$ uv run pytest tests/test_bar.py`

## Criteria

- Group 1: The job keeps every comment.
"""


def test_two_disjoint_items_of_one_repository_get_two_jobs(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    push_staged_branch(stage_repo, number=2, tasks=_PARALLEL_TASKS_TWO)
    n1 = seed_staged(store)
    n2 = seed_staged(store, pull=SECOND_PULL)

    _round(store, stage_repo)

    jobs = _jobs(kube)
    assert len(jobs) == 2
    item_labels = {job["metadata"]["labels"].get(ITEM_LABEL) for job in jobs}
    assert item_labels == {str(n1), str(n2)}


def test_two_repositories_run_one_implement_workflow_each_at_one_time(
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    """Each repository has two due items with disjoint plans. With 1 Workflow for each repository,
    the cluster gets 2 Workflows, and they share no name, label of a repository or lock (#11536)."""
    config(roadmap={"implement": {"max_parallel_jobs": 1}, "model_jobs": 6})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    push_staged_branch(stage_repo, number=2, tasks=_PARALLEL_TASKS_TWO)
    other = StageRepo(stage_repo.origin.with_name("other.git"), stage_repo.clone.with_name("other"))
    shutil.copytree(stage_repo.origin, other.origin)
    shutil.copytree(stage_repo.clone, other.clone)
    other.git("remote", "set-url", "origin", str(other.origin))
    rounds = [
        (InMemoryRoadmapStore(repo=repo), repo, held.clone)
        for repo, held in ((STAGE_REPO, stage_repo), ("example/other", other))
    ]
    for store, repo, _clone in rounds:
        for pull in (PULL, SECOND_PULL):
            route_pull_status(
                api, pull=pull, branch=branch_of(seed_staged(store, pull=pull)), repo=repo
            )

    for store, repo, clone in rounds * 2:
        run_implement_round(store, repo=repo, source=clone)
        for job in _jobs(kube):
            job["status"] = {"startedAt": "2026-11-22T20:00:00Z", "phase": "Running"}

    jobs = _jobs(kube)
    parameters = [
        {entry["name"]: entry["value"] for entry in job["spec"]["arguments"]["parameters"]}
        for job in jobs
    ]
    assert [given["repo"] for given in parameters] == [STAGE_REPO, "example/other"]
    assert len({given["lock"] for given in parameters}) == 2
    assert len({job["metadata"]["name"] for job in jobs}) == 2
    assert len({job["metadata"]["labels"]["implement-repo"] for job in jobs}) == 2


def test_two_items_that_share_a_path_get_one_job(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    push_staged_branch(stage_repo, number=2, tasks=_PARALLEL_TASKS_SHARED_PATH)
    n1 = seed_staged(store)
    seed_staged(store, pull=SECOND_PULL)

    _round(store, stage_repo)

    jobs = _jobs(kube)
    assert len(jobs) == 1
    assert jobs[0]["metadata"]["labels"].get(ITEM_LABEL) == str(n1)


def test_two_items_that_share_a_capability_spec_get_one_job(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_CAP_ONE)
    push_staged_branch(stage_repo, number=2, tasks=_PARALLEL_TASKS_CAP_TWO)
    n1 = seed_staged(store)
    seed_staged(store, pull=SECOND_PULL)

    _round(store, stage_repo)

    jobs = _jobs(kube)
    assert len(jobs) == 1
    assert jobs[0]["metadata"]["labels"].get(ITEM_LABEL) == str(n1)


def test_running_job_does_not_starve_available_slot(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 1}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    push_staged_branch(stage_repo, number=2, tasks=_PARALLEL_TASKS_TWO)
    n1 = seed_staged(store)
    n2 = seed_staged(store, pull=SECOND_PULL)

    _round(store, stage_repo)
    assert len(_jobs(kube)) == 1
    job1 = _jobs(kube)[0]
    job1["status"] = {"startedAt": "2026-11-22T20:00:00Z", "phase": "Running"}

    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    _round(store, stage_repo)
    jobs = _jobs(kube)
    assert len(jobs) == 2
    item_labels = {job["metadata"]["labels"].get(ITEM_LABEL) for job in jobs}
    assert item_labels == {str(n1), str(n2)}


def test_pending_runner_pod_blocks_new_jobs(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 1}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    push_staged_branch(stage_repo, number=2, tasks=_PARALLEL_TASKS_TWO)
    seed_staged(store)
    seed_staged(store, pull=SECOND_PULL)

    _round(store, stage_repo)
    assert len(_jobs(kube)) == 1
    job1 = _jobs(kube)[0]
    job1["status"] = {"active": 1}

    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    _round(store, stage_repo)
    assert len(_jobs(kube)) == 1


def test_claimed_item_sets_left_and_creates_no_job(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    n1 = seed_staged(store)
    item1 = store.item(n1)
    assert item1 is not None
    store.set_field(item1, ItemField.OWNER, "Human")
    _round(store, stage_repo)
    assert len(_jobs(kube)) == 0


def test_running_job_without_digit_label_is_ignored(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    push_staged_branch(stage_repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    n1 = seed_staged(store)
    _round(store, stage_repo)
    job1 = _jobs(kube)[0]
    job1["status"] = {"startedAt": "2026-11-22T20:00:00Z", "phase": "Running"}
    job1["metadata"]["labels"][ITEM_LABEL] = "not-a-digit"

    _round(store, stage_repo)
    jobs = _jobs(kube)
    assert len(jobs) == 2
    assert jobs[1]["metadata"]["labels"].get(ITEM_LABEL) == str(n1)


def test_target_change_files_error_returns_frozenset(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from devops_cli.exceptions.git import GitOperationError
    from devops_cli.roadmap.implement import implement_submit
    from devops_cli.roadmap.planned import PlannedChanges

    monkeypatch.setattr(
        implement_submit,
        "tree_files",
        MagicMock(side_effect=GitOperationError("err", operation="test")),
    )
    target = MagicMock()
    target.planned = False
    target.branch = "feat/1-foo"
    target.item.number = 1
    planned = MagicMock(spec=PlannedChanges)
    res = implement_submit._target_change_files(Path("."), planned, target)
    assert res == frozenset()


def test_collect_running_change_sets_error_returns_frozenset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import MagicMock

    from devops_cli.exceptions.git import GitOperationError
    from devops_cli.k8s.cluster_job_api import ClusterJob
    from devops_cli.roadmap.implement import implement_submit
    from devops_cli.roadmap.planned import PlannedChanges

    job = MagicMock(spec=ClusterJob)
    job.labels = {ITEM_LABEL: "1"}
    monkeypatch.setattr(
        implement_submit,
        "tree_files",
        MagicMock(side_effect=GitOperationError("err", operation="test")),
    )
    store = MagicMock()
    store.item.return_value = None
    planned = MagicMock(spec=PlannedChanges)
    planned.default = "main"
    items, sets = implement_submit._collect_running_change_sets([job], store, planned, Path("."))
    assert items == {1}
    assert sets == [frozenset()]


def test_change_folder_for_target_unplanned() -> None:
    from unittest.mock import MagicMock

    from devops_cli.roadmap.implement import implement_submit
    from devops_cli.roadmap.planned import PlannedChanges

    target = MagicMock()
    target.planned = False
    target.branch = "feat/1-foo"
    target.item.number = 1
    planned = MagicMock(spec=PlannedChanges)
    folder = implement_submit._change_folder_for_target(Path("/root"), planned, target)
    assert folder == Path("/root/openspec/changes/1-foo")


def test_report_reads_live_issue_when_brain_cache_holds_stale_in_progress(
    process_fake: Any,
    built: FakeCluster,
    shared_valkey: Any,
    valkey_server: Any,
) -> None:
    """`_report` bypasses a fresh stale `brain-issue` cache entry when a runner Job published
    `status/in-review` and `implement.result="drafted"` without Valkey access (#7063)."""
    from datetime import UTC, datetime

    from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
    from devops_cli.roadmap.implement import implement_submit
    from devops_cli.roadmap.stores.brain_issues import CachedIssue, remember_issue
    from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore
    from devops_cli.roadmap.stores.store import (
        IssueRecord,
        encode_job_record,
        select_items,
        split_record,
        with_record,
    )
    from tests.support.fakes.github import RunnerSession
    from tests.support.fakes.github_repository import GitHubFake

    now = datetime.now(UTC)
    github = GitHubFake(STAGE_REPO)
    live_body = with_record(
        "Implement feature",
        encode_job_record(
            {},
            {
                ImplementRecordKey.JOB: "runner-job-1",
                ImplementRecordKey.RESULT: "drafted",
            },
        ),
    )
    github.seed_issue(
        1,
        "Track fix",
        body=live_body,
        labels=("priority/p1-high", "status/in-review", "owner/service"),
        updated_at=now,
    )
    github.install(process_fake)
    store = GitHubRoadmapStore(STAGE_REPO, runner=github, session=RunnerSession(github))

    stale_record = IssueRecord(
        number=1,
        title="Track fix",
        url=f"https://github.com/{STAGE_REPO}/issues/1",
        body="Implement feature",
        labels=("priority/p1-high", "status/in-progress", "owner/service"),
        updated_at=now,
        job_record={ImplementRecordKey.JOB.value: "runner-job-1"},
    )
    remember_issue(
        STAGE_REPO,
        CachedIssue(record=stale_record, etag='W/"1"', checked_at=now),
        private=False,
    )
    stale_item = select_items([stale_record])[0]

    implement_submit._report(
        store,
        ClusterJobs(),
        STAGE_REPO,
        stale_item,
        "runner-job-1",
        ClusterJob(name="runner-job-1", state=JobState.SUCCEEDED),
        NO_PLANS,
    )

    live_labels = {lbl["name"] for lbl in github.issues[1]["labels"]}
    _, live_marks = split_record(github.issues[1]["body"], issue="#1")
    assert github.comments.get(1, []) == []
    assert "status/in-review" in live_labels
    assert "status/blocked" not in live_labels
    assert "owner/service" not in live_labels
    assert live_marks.get(ImplementRecordKey.JOB_STATE.value) == "succeeded"
    assert ImplementRecordKey.STOPPED.value not in live_marks
    assert ImplementRecordKey.FAILURE.value not in live_marks


def test_report_skips_stop_write_when_service_release_sees_non_stop_status(
    built: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the runner updates the issue to `In Review` after the initial read and before
    `write_status`, `_report` re-checks `_settles_as_stop` and keeps `In Review` (#7063)."""
    from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
    from devops_cli.roadmap.implement import implement_submit

    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_staged(store, status="In Progress")
    held = _held(store, number)
    store.label_issue(number, "owner/service")
    store.set_marks(held, {ImplementRecordKey.JOB: "runner-job-1"})
    held = _held(store, number)

    original_set_field = store.set_field

    def race_on_release(item_arg: Any, field: Any, value: Any, **kwargs: Any) -> Any:
        result = original_set_field(item_arg, field, value, **kwargs)
        if field is ItemField.OWNER:
            live = _held(store, number)
            original_set_field(live, ItemField.STATUS, "In Review")
            store.set_marks(_held(store, number), {ImplementRecordKey.RESULT: "drafted"})
        return result

    monkeypatch.setattr(store, "set_field", race_on_release)

    implement_submit._report(
        store,
        ClusterJobs(),
        STAGE_REPO,
        held,
        "runner-job-1",
        ClusterJob(name="runner-job-1", state=JobState.SUCCEEDED),
        NO_PLANS,
    )

    final_item = _held(store, number)
    assert final_item.status == "In Review"
    assert final_item.job_record.get(ImplementRecordKey.STOPPED.value) is None
    assert final_item.job_record.get(ImplementRecordKey.FAILURE.value) is None


def test_report_writes_job_state_before_result_line_and_no_second_line_on_repeat(
    built: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Calling `_report` twice emits only one `roadmap job result:` line, and `implement.job_state`
    is recorded before that line is emitted (#5476)."""
    from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
    from devops_cli.roadmap.implement import implement_submit

    class OrderingStore(InMemoryRoadmapStore):
        def __init__(self) -> None:
            super().__init__(repo=STAGE_REPO)
            self.logs_when_job_state_written: list[int] = []

        def set_marks(self, item: Item, marks: dict[ImplementRecordKey, str | None]) -> None:
            if ImplementRecordKey.JOB_STATE in marks:
                lines = [
                    r.getMessage()
                    for r in caplog.records
                    if "roadmap job result:" in r.getMessage()
                ]
                self.logs_when_job_state_written.append(len(lines))
            super().set_marks(item, marks)

    store = OrderingStore()
    number = seed_staged(store, status="In Review")
    store.set_marks(
        _held(store, number),
        {
            ImplementRecordKey.JOB: "runner-job-5476",
            ImplementRecordKey.RESULT: ImplementResult.DRAFTED.value,
            ImplementRecordKey.SPEND: _spend_of(1200),
        },
    )
    ended = ClusterJob(name="runner-job-5476", state=JobState.SUCCEEDED)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        implement_submit._report(
            store,
            ClusterJobs(),
            STAGE_REPO,
            _held(store, number),
            "runner-job-5476",
            ended,
            NO_PLANS,
        )
        implement_submit._report(
            store,
            ClusterJobs(),
            STAGE_REPO,
            _held(store, number),
            "runner-job-5476",
            ended,
            NO_PLANS,
        )

    result_lines = [
        r.getMessage() for r in caplog.records if "roadmap job result:" in r.getMessage()
    ]
    assert (
        len(result_lines),
        store.logs_when_job_state_written,
        "tokens=1200" in result_lines[0],
        "unit=runner-job-5476" in result_lines[0],
    ) == (
        1,
        [0],
        True,
        True,
    )


def test_two_jobs_result_line_subtracts_counted_spend(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The result line of a second Job subtracts `implement.spend_counted` (#5476)."""
    number = seed_staged(store, title="fix(roadmap): result line token counts")
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(1500)})

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _stop_with_a_failed_job(store, staged_repo, kube)
        store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(4000)})
        _stop_with_a_failed_job(store, staged_repo, kube, index=1)

    lines = [r.getMessage() for r in caplog.records if "roadmap job result:" in r.getMessage()]
    assert (
        f"item=#{number}" in lines[0] and "tokens=1500" in lines[0],
        f"item=#{number}" in lines[1] and "tokens=2500" in lines[1],
    ) == (True, True)


def test_stopped_job_without_spend_logs_zero_tokens_and_failure_class(
    built: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A stopped Job with no `implement.spend` logs `tokens=0` and its failure class (#5476)."""
    from devops_cli.k8s.cluster_job_api import ClusterJob, ClusterJobs, JobState
    from devops_cli.roadmap.implement import implement_submit

    store = InMemoryRoadmapStore(repo=STAGE_REPO)
    number = seed_staged(store, status="Blocked")
    store.set_marks(
        _held(store, number),
        {
            ImplementRecordKey.JOB: "runner-job-5476-stopped",
            ImplementRecordKey.STOPPED: "job",
            ImplementRecordKey.FAILURE: FailureClass.TYPES.value,
            ImplementRecordKey.RESULT: ImplementResult.STOPPED.value,
        },
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        implement_submit._report(
            store,
            ClusterJobs(),
            STAGE_REPO,
            _held(store, number),
            "runner-job-5476-stopped",
            ClusterJob(name="runner-job-5476-stopped", state=JobState.FAILED),
            NO_PLANS,
        )

    [line] = [r.getMessage() for r in caplog.records if "roadmap job result:" in r.getMessage()]
    assert (
        "result=stopped" in line,
        "class=types" in line,
        "tokens=0" in line,
    ) == (True, True, True)


def _marked_ready_after_the_walk(api: GitHubApiFake) -> None:
    """GitHub answers the walk of the round with the open draft, and each later read with the plan
    that the row `watch` marked ready (#8001)."""
    head = {"ref": BRANCH, "sha": ""}
    api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/{PULL}",
        github_json({**OPEN_DRAFT, "head": head}),
        github_json({"state": "open", "draft": False, "merged": False, "head": head}),
    )


def _stage_job_takes_the_item_after_the_walk(
    api: GitHubApiFake, store: InMemoryRoadmapStore, number: int
) -> None:
    """A stage Job checks the item out when the walk of the round reads its draft, after the walk
    judged the record of the item (#8001)."""

    def check_out(request: httpx2.Request) -> None:
        if request.url.path.endswith(f"/pulls/{PULL}"):
            store.set_marks(
                _held(store, number), {StageRecordKey.JOB: "devops-cli-stage-project-1-0a1b2c"}
            )

    api.before_answer = check_out


@pytest.mark.parametrize(
    "changed",
    ["marked-ready", "stage-job"],
    ids=["the-watch-row-marked-the-plan-ready", "a-stage-job-checked-the-item-out"],
)
def test_a_round_creates_no_job_for_an_item_that_changed_after_its_walk(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    changed: str,
) -> None:
    number = seed_staged(store)
    if changed == "marked-ready":
        _marked_ready_after_the_walk(api)
    else:
        _stage_job_takes_the_item_after_the_walk(api, store, number)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        _round(store, staged_repo)

    assert (_creates(kube), _owner(store, number), _record(store, number).get("implement.job")) == (
        [],
        (None, []),
        None,
    )
    assert [line for line in caplog.messages if line.startswith("The round creates no Job")] == [
        f"The round creates no Job for #{number} of {STAGE_REPO}, because the selection no "
        f"longer takes it. `devops roadmap explain {number}` gives the reason."
    ]


def _job_leaves_the_item_out(
    store: InMemoryRoadmapStore, repo: StageRepo, kube: FakeCluster, number: int, index: int = 0
) -> None:
    """The runner of Job `index` records that it left the item out, its Job completes, and a
    round reports it."""
    store.set_marks(_held(store, number), {ImplementRecordKey.RESULT: ImplementResult.SKIPPED})
    _end(kube, "Complete", index)
    _round(store, repo)


def _ready_item(store: InMemoryRoadmapStore) -> int:
    """A Staged item whose Status the Service wrote, so the sweep of a round may set it."""
    number = seed_staged(store)
    store.set_field(_held(store, number), ItemField.STATUS, "Ready")
    return number


def _attempts(item_class: str = "chore") -> tuple[float, ...]:
    """The attempts that the Service counted, each result and each failure class."""
    return (
        *(_implement_jobs(item_class, result) for result in ("succeeded", "failed", "skipped")),
        *(_failures(klass.value) for klass in FailureClass),
    )


@pytest.mark.parametrize(
    ("merged", "status"), [(False, "Ready"), (True, "Planned")], ids=["staged", "planned"]
)
def test_a_job_that_left_its_item_out_records_no_stop_and_counts_no_attempt(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    app_slug: None,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    merged: bool,
    status: str,
) -> None:
    """The item goes back to the Status that its plan gives, so a later round can take it. The log
    of the pod says why the Job counts for nothing."""
    push_staged_branch(stage_repo)
    number = _ready_item(store)
    _round(store, stage_repo)
    # A stage Job holds the item, so the round of the report creates no new Job.
    store.set_marks(_held(store, number), {StageRecordKey.JOB: "devops-cli-stage-x"})
    if merged:
        merge_plan(stage_repo, number)
    before = _attempts()
    working = _held(store, number).status

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"), job_lines_to_stderr():
        _job_leaves_the_item_out(store, stage_repo, kube, number)

    lines = capsys.readouterr().err.splitlines()
    record = _record(store, number)
    held = _held(store, number)
    assert (
        working,
        held.status,
        _owner(store, number),
        record["implement.job_state"],
        record.get("implement.stopped"),
        record.get("implement.failure"),
        record.get("implement.continuations"),
        record["implement.skips"],
        _comments(store, number),
        len(_creates(kube)),
        _attempts(),
        [line for line in caplog.messages if line.startswith("roadmap job result:")],
    ) == (
        "In Progress",
        status,
        (None, []),
        "succeeded",
        None,
        None,
        None,
        "1",
        [],
        1,
        before,
        [],
    )
    assert (
        f"Implement Job {record['implement.job']} left #{number} of {STAGE_REPO} out, so the "
        "round counts no attempt. Jobs in a row that left the item out: 1."
    ) in [json.loads(line)["message"] for line in lines]


def test_an_item_that_a_job_left_out_gets_a_job_again_when_the_selection_takes_it(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = _ready_item(store)
    _round(store, staged_repo)

    _job_leaves_the_item_out(store, staged_repo, kube, number)

    assert (
        len(_creates(kube)),
        _held(store, number).status,
        _record(store, number).get("implement.continuations"),
    ) == (2, "In Progress", None)


@pytest.mark.usefixtures("no_continuation")
def test_the_fourth_job_in_a_row_that_leaves_an_item_out_stops_it(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The selection of the Service takes the item and the Job leaves it out, again and again:
    the two do not agree, so the item stops and a person sees it."""
    number = _ready_item(store)
    _round(store, staged_repo)
    for index in range(3):
        _job_leaves_the_item_out(store, staged_repo, kube, number, index)
    free = (_record(store, number).get("implement.stopped"), len(_creates(kube)))
    before = _failures("ci_infra")

    _job_leaves_the_item_out(store, staged_repo, kube, number, 3)

    record = _record(store, number)
    assert (
        free,
        _held(store, number).status,
        record["implement.stopped"],
        record["implement.failure"],
        _failures("ci_infra") - before,
        len(_creates(kube)),
        len(_comments(store, number)),
    ) == ((None, 4), "Blocked", "job", "ci_infra", 1, 4, 1)


def test_a_job_with_another_end_starts_the_count_of_the_left_out_jobs_again(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = _ready_item(store)
    _round(store, staged_repo)
    _job_leaves_the_item_out(store, staged_repo, kube, number)
    counted = _record(store, number)["implement.skips"]
    store.set_field(_held(store, number), ItemField.STATUS, "In Review")
    store.set_marks(_held(store, number), {ImplementRecordKey.RESULT: ImplementResult.DRAFTED})
    _end(kube, "Complete", 1)

    _round(store, staged_repo)

    assert (counted, _record(store, number).get("implement.skips")) == ("1", None)


def test_a_job_that_left_out_a_claimed_item_keeps_the_claim_and_the_status(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = _ready_item(store)
    _round(store, staged_repo)
    store.as_actor("alice").add_label(number, "owner/human")

    _job_leaves_the_item_out(store, staged_repo, kube, number)

    record = _record(store, number)
    assert (
        _held(store, number).status,
        _owner(store, number),
        record["implement.job_state"],
        record.get("implement.stopped"),
    ) == ("In Progress", ("Human", ["owner/human"]), "succeeded", None)


@pytest.mark.parametrize(
    ("effort_value", "expected"),
    [("Low", "effort=low"), (None, "effort=none")],
)
def test_implement_result_line_carries_effort_after_first_pass(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    effort_value: str | None,
    expected: str,
) -> None:
    """An ended implement Job logs `effort=<low|none>` right after `first_pass=` (#6008)."""
    from devops_cli.roadmap.job_result import LINE_PREFIX

    number = _ready_item(store)
    _round(store, staged_repo)
    store.set_field(_held(store, number), ItemField.EFFORT, effort_value)
    store.set_field(_held(store, number), ItemField.STATUS, "In Review")
    store.set_marks(_held(store, number), {ImplementRecordKey.RESULT: ImplementResult.DRAFTED})
    _end(kube, "Complete")

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round(store, staged_repo)

    lines = [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith(f"{LINE_PREFIX} job=implement ")
    ]
    assert len(lines) == 1
    assert f" first_pass=true {expected} " in lines[0]


@pytest.mark.usefixtures("no_continuation")
def test_implement_attempts_count_across_retries_and_reset_on_drafted(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """First implement check-out writes `attempt=1`; second check-out after a stopped attempt
    writes `attempt=2`; a drafted attempt resets `implement.attempts` to `0` so the next check-out
    writes `attempt=1` (#7077)."""
    from tests.support.roadmap_job_result import result_fields

    number = _ready_item(store)

    # Attempt 1: stops -> result line has attempt=1, implement.attempts stays "1"
    _round(store, staged_repo)
    assert _record(store, number)[ImplementRecordKey.ATTEMPTS] == "1"
    _end(kube, "Failed")
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round(store, staged_repo)
    fields1 = [entry for entry in result_fields(caplog) if entry.get("job") == "implement"]
    assert len(fields1) == 1
    assert fields1[0]["attempt"] == "1"
    assert _record(store, number)[ImplementRecordKey.ATTEMPTS] == "1"

    # Clear stop and run attempt 2: drafts -> result line has attempt=2, resets implement.attempts="0"
    caplog.clear()
    kube.custom_objects.objects[WORKFLOWS] = []
    store.set_field(_held(store, number), ItemField.STATUS, "Planned")
    store.set_marks(
        _held(store, number),
        {
            ImplementRecordKey.STOPPED: None,
            ImplementRecordKey.FAILURE: None,
            ImplementRecordKey.JOB: None,
            ImplementRecordKey.JOB_STATE: None,
        },
    )
    _round(store, staged_repo)
    assert _record(store, number)[ImplementRecordKey.ATTEMPTS] == "2"
    store.set_field(_held(store, number), ItemField.STATUS, "In Review")
    store.set_marks(_held(store, number), {ImplementRecordKey.RESULT: ImplementResult.DRAFTED})
    _end(kube, "Complete")
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round(store, staged_repo)
    fields2 = [entry for entry in result_fields(caplog) if entry.get("job") == "implement"]
    assert len(fields2) == 1
    assert fields2[0]["attempt"] == "2"

    # Drafted check-in reset implement.attempts to "0", so the next check-out starts at "1"
    attempt_writes = [
        w.value
        for w in store.job_writes()
        if w.number == number and w.key == ImplementRecordKey.ATTEMPTS
    ]
    assert attempt_writes == ["1", "2", "0", "1"]
    assert _record(store, number)[ImplementRecordKey.ATTEMPTS] == "1"

    # Reporting the post-reset attempt writes attempt=1 on its result line
    caplog.clear()
    store.set_field(_held(store, number), ItemField.STATUS, "In Review")
    store.set_marks(_held(store, number), {ImplementRecordKey.RESULT: ImplementResult.DRAFTED})
    _end(kube, "Complete", -1)
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round(store, staged_repo)
    fields3 = [entry for entry in result_fields(caplog) if entry.get("job") == "implement"]
    assert len(fields3) == 1
    assert fields3[0]["attempt"] == "1"


def test_a_create_is_refused_when_the_request_of_the_template_fits_no_node(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The agent pod of the template asks for more memory than any node holds, so the pod would
    stay Pending to the deadline (#10655). The create is refused, and the item keeps no record."""
    number = seed_staged(store)
    kube.core.answers["list_node"] = [
        node("small", allocatable={"memory": "8Gi"}),
        node("tainted", unschedulable=True, allocatable={"memory": "512Gi"}),
    ]

    with pytest.raises(ClusterJobError, match="no node"):
        _round(store, staged_repo)

    assert (_creates(kube), _record(store, number).get("implement.job")) == ([], None)


def test_a_create_goes_on_when_one_node_holds_the_request_of_the_template(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    seed_staged(store)
    kube.core.answers["list_node"] = [
        node("small", allocatable={"memory": "8Gi"}),
        node("large", allocatable={"memory": "64Gi"}),
    ]

    _round(store, staged_repo)

    assert len(_creates(kube)) == 1


# ── The effort of a plan (#11289) ───────────────────────────────────────────────────────────


def _seed_measured(
    store: InMemoryRoadmapStore,
    tasks: int | None,
    *,
    labels: tuple[str, ...] = ("type/bug",),
    status: str = "Planned",
    pull: int = PULL,
    record: bool = True,
) -> int:
    """An item of an alert: it has a type and a priority, and no effort. The Service measured its
    plan at `tasks` tasks, or has no measure with None."""
    number = seed_staged(store, labels=labels, status=status, pull=pull, record=record)
    if tasks is not None:
        store.set_marks(_held(store, number), {StageRecordKey.SIZE: StageSize(tasks=tasks).record})
    return number


def _effort_writes(store: InMemoryRoadmapStore) -> list[tuple[int | None, str | None]]:
    """The item and the value of each effort that a job wrote, in order."""
    return [
        (write.number, write.value)
        for write in store.job_writes()
        if (write.operation, write.key) == ("set_field", ItemField.EFFORT.value)
    ]


@pytest.mark.parametrize("merged", [False, True], ids=["staged", "planned"])
def test_an_alert_item_with_no_effort_goes_from_refine_to_an_implement_job(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    merged: bool,
) -> None:
    """The incident step files an item with a type and a priority. Refine sets it Ready, and the
    stage writer pushes its plan and records the size of the plan. The implement round gives the
    item its effort and creates its Job, before and after a person merges the plan (#11289)."""
    number = store.seed_issue(
        TITLE,
        body=BODY,
        labels=("type/bug", "scope/monitoring"),
        fields={ItemField.STATUS: "New", ItemField.PRIORITY: "P2-Medium"},
    )
    write_status(store, _held(store, number), StatusFacts())
    opened = {"number": PULL, "html_url": f"https://github.com/{STAGE_REPO}/pull/{PULL}"}
    api.route("POST", f"/repos/{STAGE_REPO}/pulls", github_json(opened, status=201))
    api.route("POST", f"/repos/{STAGE_REPO}/issues/{PULL}/labels", github_json([]))
    api.route("POST", f"/repos/{STAGE_REPO}/issues/{PULL}/comments", github_json({"id": 9}))
    change = StagedChange(
        StageTarget(_held(store, number), "fix", BRANCH.partition("-")[2]),
        f"docs(spec): plan #{number} Keep every comment",
        f"Plans #{number}",
        {
            f"{CHANGE_DIR}/.openspec.yaml": "schema: spec-driven\n",
            f"{CHANGE_DIR}/proposal.md": PROPOSAL,
            f"{CHANGE_DIR}/tasks.md": TASKS,
        },
        True,
    )
    base = stage_repo.origin_git("rev-parse", "HEAD").strip()
    staged = apply_stage(
        store, StagePlan(STAGE_REPO, sha=base, ready=(change,)), source=stage_repo.clone
    )
    assert ([f.reason for f in staged.failed], staged.staged) == ([], (number,))
    if merged:
        merge_plan(stage_repo, number)
        stage_repo.git("push", "-q", "origin", "--delete", BRANCH)
    assert (_held(store, number).status, _held(store, number).effort) == ("Ready", None)

    _round(store, stage_repo)

    assert (_effort_writes(store), [_workflow_params(job)["item"] for job in _jobs(kube)]) == (
        [(number, "Low")],
        [str(number)],
    )


def test_a_round_gives_each_planned_bug_item_the_effort_of_the_size_of_its_plan(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The items were planned before the round, and the next round writes no second effort."""
    merge_plan(stage_repo, 3)
    items = {tasks: _seed_measured(store, tasks, pull=PULL + tasks) for tasks in (1, 5, 6, 20, 21)}

    _round(store, stage_repo)
    _round(store, stage_repo)

    assert _effort_writes(store) == [
        (items[1], "Low"),
        (items[5], "Low"),
        (items[6], "Medium"),
        (items[20], "Medium"),
        (items[21], "High"),
    ]
    assert [_workflow_params(job)["item"] for job in _jobs(kube)] == [str(items[6])]


def test_a_staged_item_with_25_tasks_gets_the_effort_high_and_no_job(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = _seed_measured(store, 25, status="Ready")

    _round(store, staged_repo)

    assert (_effort_writes(store), _creates(kube)) == ([(number, "High")], [])


@pytest.mark.parametrize(
    ("seed", "effort"),
    [
        ({"tasks": 2, "labels": ("type/bug", "effort/high")}, "High"),
        ({"tasks": None}, None),
        ({"tasks": 0}, None),
        ({"tasks": 2, "labels": ("type/feature",)}, None),
        ({"tasks": 2, "status": "Ready", "record": False}, None),
        ({"tasks": 2, "record": False}, None),
        ({"tasks": 2, "status": "Blocked"}, None),
    ],
    ids=[
        "an effort",
        "no size",
        "no task",
        "no bug",
        "a rejected plan",
        "a plan by hand after a rejected plan",
        "blocked",
    ],
)
def test_a_round_writes_no_effort_for_an_item_that_lacks_none_or_has_no_measured_plan(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    seed: dict[str, Any],
    effort: str | None,
) -> None:
    number = _seed_measured(store, **seed)

    _round(store, stage_repo)

    assert (_effort_writes(store), _held(store, number).effort, _creates(kube)) == ([], effort, [])


def test_a_round_that_waits_for_a_job_gives_an_effort_too(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    seed_staged(store)
    _round(store, staged_repo)
    number = _seed_measured(store, 7, pull=SECOND_PULL)

    outcome = _round(store, staged_repo)

    assert (outcome, _effort_writes(store)) == (JobOutcome(queue=1), [(number, "Medium")])


def test_an_effort_that_fails_does_not_stop_the_next_item_and_fails_the_row(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    fine = _seed_measured(store, 2, status="Ready")
    broken = _seed_measured(store, 2, pull=SECOND_PULL)
    store.fail_write(write="set_field", item=broken)

    with pytest.raises(RoadmapStageError, match=rf"#{broken} \(GitHubOperationError"):
        _round(store, staged_repo)

    assert (_effort_writes(store), len(_creates(kube))) == ([(fine, "Low")], 1)


def test_a_rate_limit_stops_the_efforts(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    first = _seed_measured(store, 2)
    _seed_measured(store, 2, pull=SECOND_PULL)
    limit = GitHubRateLimitError("No requests are left.", operation="roadmap.write")
    store.fail_write(write="set_field", item=first, error=limit)

    with pytest.raises(GitHubRateLimitError, match="No requests are left"):
        _round(store, stage_repo)

    assert _effort_writes(store) == []


def test_an_item_that_a_person_changed_after_the_listing_of_the_round_gets_no_effort(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The listing of the round can be minutes old. The round reads each item again before it
    writes, so the effort and the close of a person win, and the row does not fail."""
    number, changed, closed = (_seed_measured(store, 2, pull=PULL + n) for n in range(3))
    listing = store.items()
    monkeypatch.setattr(store, "items", lambda: listing)
    store.as_actor("alice").add_label(changed, "effort/high")
    store.close_by_hand(closed, CloseReason.COMPLETED)

    _round(store, stage_repo)

    assert (_effort_writes(store), _held(store, changed).effort) == ([(number, "Low")], "High")


def test_a_plan_of_the_command_writes_no_effort(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake
) -> None:
    """`--plan --why` and `--item` read only (#11289)."""
    number = _seed_measured(store, 2, status="Ready")
    before = store.job_writes()

    listed = plan_implement(
        store,
        repo=STAGE_REPO,
        source=staged_repo.clone,
        filters=parse_implement_filters(()),
        why=True,
    )
    named = plan_implement(
        store,
        repo=STAGE_REPO,
        source=staged_repo.clone,
        filters=parse_implement_filters(()),
        item_number=number,
    )

    assert ([left.number for left in listed.unmatched], len(named.selected)) == ([number], 1)
    assert store.job_writes() == before


# ── A Job that fails at its start (#11389) ───────────────────────────────────────────────────

ERROR_LINE = "✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated"
START_FAILURE_LOG = f"    return self.x()  # pyright: ignore[reportPrivateUsage]\n{ERROR_LINE}\n"


def _fail_at_the_start(
    store: InMemoryRoadmapStore,
    repo: StageRepo,
    kube: FakeCluster,
    log: str = START_FAILURE_LOG,
    index: int = 0,
) -> None:
    """Workflow `index` ends Failed with `log`, its runner records nothing, and a round reports it."""
    name = _jobs(kube)[index]["metadata"]["name"]
    _end(kube, "Failed", index)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = log
    _round(store, repo)


@pytest.mark.parametrize(
    ("merged", "status"), [(False, "Ready"), (True, "Planned")], ids=["staged", "planned"]
)
def test_a_start_failure_counts_no_attempt_of_its_item(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    app_slug: None,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    merged: bool,
    status: str,
) -> None:
    """The item goes back to the Status that its plan gives, with the count of attempts that it had
    before the Job. The counters and the comment name the class."""
    push_staged_branch(stage_repo)
    number = _ready_item(store)
    store.set_marks(_held(store, number), {ImplementRecordKey.ATTEMPTS: "2"})
    _round(store, stage_repo)
    # A stage Job holds the item, so the round of the report creates no new Job.
    store.set_marks(
        _held(store, number),
        {StageRecordKey.JOB: "devops-cli-stage-x", ImplementRecordKey.JOB_DIGEST: DIGEST_A},
    )
    if merged:
        merge_plan(stage_repo, number)
    during = (_held(store, number).status, _record(store, number)["implement.attempts"])
    before = (_failures("job_start_failed"), _implement_jobs("fix", "failed"))

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        _fail_at_the_start(store, stage_repo, kube)

    record = _record(store, number)
    (comment,) = [c for c in _comments(store, number) if c.startswith(MARKER)]
    assert (
        during,
        _held(store, number).status,
        _owner(store, number),
        record["implement.job_state"],
        record["implement.attempts"],
        record.get("implement.stopped"),
        record.get("implement.failure"),
        record.get("implement.result"),
        record.get("implement.continuations"),
    ) == (("In Progress", "3"), status, (None, []), "failed", "2", None, None, None, "1")
    assert (
        _failures("job_start_failed") - before[0],
        _implement_jobs("fix", "failed") - before[1],
        _consecutive_failures_count("job_start_failed"),
    ) == (1, 1, 1)
    assert [line for line in caplog.messages if line.startswith("roadmap job result:")] == []
    assert (ERROR_LINE in comment, "`job_start_failed`" in comment, "Blocked" in comment) == (
        True,
        True,
        False,
    )
    assert "again with no `implement: retry` (continuation 1 of 2)" in comment


def test_a_start_failure_with_no_continuations_in_the_settings_is_a_stop(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    config(roadmap={"implement": {"continuations_per_item": 0}})
    number = _ready_item(store)
    _round(store, staged_repo)

    _fail_at_the_start(store, staged_repo, kube)

    assert (_held(store, number).status, len(_creates(kube))) == ("Blocked", 1)


def test_a_start_failure_of_a_closed_item_writes_no_comment(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = _ready_item(store)
    _round(store, staged_repo)
    store.close(number, CloseReason.COMPLETED)

    _fail_at_the_start(store, staged_repo, kube)

    assert (
        _held(store, number).status,
        _record(store, number)["implement.job_state"],
        _comments(store, number),
        _consecutive_failures_count("job_start_failed"),
    ) == (None, "failed", [], 1)


@pytest.mark.parametrize(
    ("tokens", "status", "marks", "failure_class"),
    [
        pytest.param(0, "In Review", {}, "job_start_failed", id="no-token"),
        pytest.param(40, "In Review", {}, "types", id="tokens"),
        pytest.param(
            0,
            "Blocked",
            {ImplementRecordKey.STOPPED: "agent", ImplementRecordKey.FAILURE: "provider"},
            "provider",
            id="a-stop-of-the-runner",
        ),
    ],
)
def test_an_item_that_changes_during_the_report_keeps_its_status_and_the_class_of_its_job(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tokens: int,
    status: str,
    marks: dict[ImplementRecordKey, str | None],
    failure_class: str,
) -> None:
    """The release counts the spend on the record, so a later count of the new tokens gives 0. A
    stop that the runner writes in that time keeps its class and its result line."""
    number = _ready_item(store)
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(tokens)})
    write = store.set_field

    def change_on_release(item: Any, field: ItemField, value: Any, **kwargs: Any) -> Any:
        result = write(item, field, value, **kwargs)
        if field is ItemField.OWNER:
            write(_held(store, number), ItemField.STATUS, status)
            store.set_marks(_held(store, number), marks)
        return result

    monkeypatch.setattr(store, "set_field", change_on_release)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        _fail_at_the_start(store, staged_repo, kube)

    counted = [name for name in ("job_start_failed", "types", "provider") if _failures(name)]
    lines = [line for line in caplog.messages if line.startswith("roadmap job result:")]
    assert (_held(store, number).status, counted) == (status, [failure_class])
    assert len(lines) == int(failure_class != "job_start_failed")


# ── The hold of the implement lane (#11389) ──────────────────────────────────────────────────


def _hold_lane(*, ago: timedelta, repo: str = STAGE_REPO, digest: str = DIGEST_A) -> datetime:
    """Four start failures of `repo` in a row on the image `digest`, the last one `ago` and one day
    after the others. The start time of the hold."""
    last = datetime.now(UTC) - ago
    since = last - timedelta(days=1)
    for at in (since, since, since, last):
        get_consecutive_failures().failed(
            repo, FailureClass.JOB_START_FAILED.value, job_digest=digest, at=at
        )
    return since


def _two_disjoint_items(store: InMemoryRoadmapStore, repo: StageRepo) -> tuple[int, int]:
    push_staged_branch(repo, number=1, tasks=_PARALLEL_TASKS_ONE)
    push_staged_branch(repo, number=2, tasks=_PARALLEL_TASKS_TWO)
    return seed_staged(store), seed_staged(store, pull=SECOND_PULL)


def test_three_start_failures_in_a_row_hold_the_lane(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    """The fourth Job does not start, and the item stays eligible (#11389)."""
    config(roadmap={"implement": {"continuations_per_item": 4}})
    number = _ready_item(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    for index in range(3):
        _fail_at_the_start(store, staged_repo, kube, index=index)

    _round(store, staged_repo)

    hold = get_consecutive_failures().hold(STAGE_REPO)
    assert (len(_creates(kube)), _held(store, number).status) == (3, "Ready")
    assert hold is not None
    assert hold.job_digest == DIGEST_A


def _ready_items(
    store: InMemoryRoadmapStore, api: GitHubApiFake, repo: StageRepo, count: int
) -> list[int]:
    """`count` Ready Staged items of `repo`, each with its branch and its draft pull request."""
    pulls = [PULL, SECOND_PULL, *range(7, 7 + max(count - 2, 0))]
    items: list[int] = []
    for number, pull in enumerate(pulls[:count], start=1):
        push_staged_branch(repo, number=number)
        if pull not in (PULL, SECOND_PULL):
            route_pull_status(api, pull=pull, branch=branch_of(number))
        item = seed_staged(store, pull=pull)
        store.set_field(_held(store, item), ItemField.STATUS, "Ready")
        items.append(item)
    return items


def _tool_call_and_error_log() -> str:
    """The log of a Job that made a tool call and then ended with an error line of the CLI."""
    call = MESSAGES.roadmap.agent_tool_call.format(number=1, tool="shell", outcome="ok")
    return f"{call}\n{ERROR_LINE}\n"


def test_a_job_with_recorded_spend_and_no_result_is_no_start_failure(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The Job spent tokens on a model call, so its log is no start failure (#11674)."""
    config(roadmap={"implement": {"continuations_per_item": 0}})
    number = _ready_item(store)
    _roll(kube, DIGEST_A)
    _round(store, staged_repo)
    store.set_field(_held(store, number), ItemField.STATUS, "In Progress")
    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(40)})
    before = (
        _failures("job_start_failed"),
        _consecutive_failures_count("job_start_failed"),
    )

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        _fail_at_the_start(store, staged_repo, kube, log=_tool_call_and_error_log())

    lines = [line for line in caplog.messages if line.startswith("roadmap job result:")]
    assert _record(store, number)["implement.failure"] == "ci_infra"
    assert len(lines) == 1
    assert "class=ci_infra" in lines[0]
    assert "tokens=40" in lines[0]
    assert (
        _failures("job_start_failed") - before[0],
        _consecutive_failures_count("job_start_failed") - before[1],
    ) == (0, 0)


def test_three_spent_crashes_in_a_row_hold_no_lane(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    """A Job with recorded spend is no start failure, so three of them hold no lane (#11674)."""
    config(roadmap={"implement": {"continuations_per_item": 4}})
    items = _ready_items(store, api, stage_repo, 4)
    _roll(kube, DIGEST_A)
    _round(store, stage_repo)
    for index, item in enumerate(items[:3]):
        store.set_field(_held(store, item), ItemField.STATUS, "In Progress")
        store.set_marks(_held(store, item), {ImplementRecordKey.SPEND: _spend_of(40)})
        _fail_at_the_start(store, stage_repo, kube, log=_tool_call_and_error_log(), index=index)

    _round(store, stage_repo)

    assert get_consecutive_failures().hold(STAGE_REPO) is None
    assert len(_jobs(kube)) == 4


def test_a_job_with_no_spend_and_no_result_keeps_job_start_failed_and_the_hold(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A Job that stops before its first model call keeps the class `job_start_failed`, 0 tokens
    and the hold of its lane (#11674)."""
    config(roadmap={"implement": {"continuations_per_item": 0}})
    items = _ready_items(store, api, stage_repo, 3)
    _roll(kube, DIGEST_A)
    _round(store, stage_repo)
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        for index, item in enumerate(items):
            store.set_field(_held(store, item), ItemField.STATUS, "In Progress")
            _fail_at_the_start(store, stage_repo, kube, index=index)

    lines = [line for line in caplog.messages if line.startswith("roadmap job result:")]
    assert len(lines) == 3
    assert all("class=job_start_failed" in line and "tokens=0" in line for line in lines)
    assert get_consecutive_failures().hold(STAGE_REPO) is not None


def test_a_held_lane_creates_no_job_and_writes_nothing_on_the_item(
    store: InMemoryRoadmapStore,
    staged_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    number = _ready_item(store)
    _roll(kube, DIGEST_A)
    since = _hold_lane(ago=timedelta(minutes=20))
    record = _record(store, number)

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        _round(store, staged_repo)

    assert (len(_creates(kube)), _held(store, number).status) == (0, "Ready")
    assert _record(store, number) == record
    assert gauge_value(
        _otlp(),
        SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP.name,
        {"repo": STAGE_REPO, "class": "job_start_failed"},
    ) == pytest.approx(since.timestamp(), abs=1)
    assert (
        MESSAGES.roadmap.implement_held.format(
            repo=STAGE_REPO, since=f"{since:%Y-%m-%dT%H:%M:%SZ}", failure_class="job_start_failed"
        )
        in caplog.messages
    )


def test_a_hold_of_another_repository_holds_no_job_and_sends_no_series(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """A sweep pod of a repository with no hold sends no series of the hold (#8023)."""
    seed_staged(store)
    _roll(kube, DIGEST_A)
    _hold_lane(ago=timedelta(minutes=20), repo="example/other")

    _round(store, staged_repo)

    assert len(_creates(kube)) == 1
    assert _otlp().points(SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP.name) == []


@pytest.mark.parametrize(
    ("digest", "ago"),
    [
        pytest.param(DIGEST_B, timedelta(minutes=20), id="new-image"),
        pytest.param(DIGEST_A, timedelta(hours=2), id="one-hour"),
    ],
)
def test_a_held_lane_runs_one_test_job_at_a_time(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    config: Callable[..., Path],
    digest: str,
    ago: timedelta,
) -> None:
    """Two items are due and two Jobs may run, but a held lane starts one Job, and no second one
    while the first runs (#11389)."""
    config(roadmap={"implement": {"max_parallel_jobs": 2}})
    _two_disjoint_items(store, stage_repo)
    _roll(kube, digest)
    _hold_lane(ago=ago)

    _round(store, stage_repo)
    in_one_round = len(_jobs(kube))
    _jobs(kube)[0]["status"] = {"startedAt": "2026-11-22T20:00:00Z", "phase": "Running"}
    _round(store, stage_repo)

    assert (in_one_round, len(_jobs(kube))) == (1, 1)


def test_a_test_job_that_fails_at_its_start_keeps_the_hold(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The hour starts again on the new image, and the hold keeps its start time."""
    _ready_item(store)
    _roll(kube, DIGEST_B)
    since = _hold_lane(ago=timedelta(minutes=20))
    _round(store, staged_repo)

    _fail_at_the_start(store, staged_repo, kube)
    _round(store, staged_repo)

    hold = get_consecutive_failures().hold(STAGE_REPO)
    assert hold is not None
    assert (len(_creates(kube)), hold.since, hold.job_digest) == (1, since, DIGEST_B)


def test_a_missing_cronjob_keeps_a_held_lane_held(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, cluster: FakeCluster
) -> None:
    """A digest that the API does not give shows no new image."""
    seed_staged(store)
    _hold_lane(ago=timedelta(minutes=20))

    _round(store, staged_repo)

    assert _creates(cluster) == []


def test_a_test_job_with_a_model_call_ends_the_hold(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    """The Job recorded tokens and then failed a type check: the item stops as before."""
    number = _ready_item(store)
    _roll(kube, DIGEST_A)
    _hold_lane(ago=timedelta(hours=2))
    _round(store, staged_repo)
    store.set_marks(_held(store, number), {ImplementRecordKey.SPEND: _spend_of(40)})

    _fail_at_the_start(
        store, staged_repo, kube, log="src/a.py:3: error: Incompatible types [assignment]\n"
    )

    record = _record(store, number)
    assert (
        _held(store, number).status,
        record["implement.stopped"],
        record["implement.failure"],
        get_consecutive_failures().hold(STAGE_REPO),
    ) == ("Blocked", "job", "types", None)


def test_the_record_of_a_created_job_holds_the_digest_of_the_runner_image(
    store: InMemoryRoadmapStore, staged_repo: StageRepo, api: GitHubApiFake, kube: FakeCluster
) -> None:
    number = seed_staged(store)
    _roll(kube, DIGEST_A)

    _round(store, staged_repo)

    assert _record(store, number)["implement.job_digest"] == DIGEST_A


def test_one_item_whose_jobs_all_fail_at_their_start_leaves_the_lane_to_the_next_item(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    api: GitHubApiFake,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The item uses its 2 continuations and the next Job is a stop, so the test Job of the held
    lane runs on the other item. A model call of that Job ends the hold (#11389)."""
    faulty, other = _two_disjoint_items(store, stage_repo)
    for number in (faulty, other):
        store.set_field(_held(store, number), ItemField.STATUS, "Ready")
    _roll(kube, DIGEST_A)
    _round(store, stage_repo)
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap"):
        for index in range(3):
            _fail_at_the_start(store, stage_repo, kube, index=index)
    lines = [line for line in caplog.messages if line.startswith("roadmap job result:")]
    record = _record(store, faulty)
    held = get_consecutive_failures().hold(STAGE_REPO)
    _roll(kube, DIGEST_B)

    _round(store, stage_repo)
    store.set_marks(_held(store, other), {ImplementRecordKey.SPEND: _spend_of(40)})
    _fail_at_the_start(store, stage_repo, kube, log="FAILED tests/test_bar.py\n", index=3)

    assert [job["metadata"]["labels"][ITEM_LABEL] for job in _creates(kube)] == [
        *[str(faulty)] * 3,
        str(other),
    ]
    assert (
        _held(store, faulty).status,
        record["implement.stopped"],
        record["implement.failure"],
        record["implement.continuations"],
        record["implement.attempts"],
    ) == ("Blocked", "job", "job_start_failed", "2", "1")
    assert held is not None
    assert get_consecutive_failures().hold(STAGE_REPO) is None
    comments = [c for c in _comments(store, faulty) if "`job_start_failed`" in c]
    assert ["(continuation " in c for c in comments] == [True, True, False]
    assert len(lines) == 1
