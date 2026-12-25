"""The `stage` row of the Service's status lane: a round submits one stage Workflow for each Ready
item that has none, up to `roadmap.stage.jobs`, and recovers the check-out of a Workflow that is
gone or ended with no check-in (#4559, #6594).

Git runs for real on a clone with an `origin`, GitHub and the Kubernetes API are faked at their
edges. The unit of an item is an Argo Workflow of WorkflowTemplate `roadmap-stage`: the row reads
no template and makes no Job, and a Workflow ends as the exit code of its container `main` says.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from devops_cli.config.constants import (
    CONST_K8S_SERVICE_HOST_ENV,
    CONST_ROADMAP_OWNER_SERVICE,
    CONST_ROADMAP_STAGE_COMMENT_MARKER,
)
from devops_cli.config.settings import RoadmapConfig
from devops_cli.exceptions import RoadmapStageError
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import (
    JOB_NAME_LABEL,
    JOB_NAME_LABEL_VALUE,
    OWNER_LABEL,
    REPO_LABEL,
    WORKFLOW_POD_SELECTOR_LABEL,
    stage_job_labels,
)
from devops_cli.roadmap import run
from devops_cli.roadmap.job_launcher import CREATED_AT_ANNOTATION
from devops_cli.roadmap.run import MODEL_ROWS, NO_MODEL_ROWS, JobOutcome
from devops_cli.roadmap.stage.stage_job import JobCheckIn
from devops_cli.roadmap.stage.stage_left_out import LeftOutKind
from devops_cli.roadmap.stage.stage_submit import job_name_of, run_stage_round
from devops_cli.roadmap.stores.store import Item, StageRecordKey
from devops_cli.telemetry.instruments import SERVICE_STAGE_JOBS_TOTAL
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.github import github_json
from tests.support.fakes.kubernetes import api_exception, pod
from tests.support.fakes.otlp import FakeCollector, counter_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_job_result import result_fields
from tests.support.roadmap_stage import STAGE_NAME, STAGE_REPO, StageRepo, seed_stageable

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.support.fakes.github import GitHubApiFake
    from tests.support.fakes.kubernetes import FakeCluster

pytestmark = [pytest.mark.usefixtures("keyring_store"), pytest.mark.live("git")]

STAGE_ROW = next(row for row in NO_MODEL_ROWS if row.name == "stage")
JOBS = ("batch", "v1", "jobs")
WORKFLOWS = ("argoproj.io", "v1alpha1", "workflows")
REPO = RepoRef(STAGE_REPO)
NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)
BRANCH = "fix/1-the-job-drops-a-comment"
OTHER_KEY_JOB = "devops-cli-stage-roadmap-1-0000000000"
# The message of Argo for a unit past its deadline.
DEADLINE_MESSAGE = "Step exceeded its deadline"


_OTLP: FakeCollector | None = None


@pytest.fixture(autouse=True)
def counters(otlp: FakeCollector) -> None:
    """Each test reads the counters of its own round from the OTLP export."""
    global _OTLP
    _OTLP = otlp
    GLOBAL_METRICS.reset()


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=STAGE_REPO)


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    """The fake cluster. The stage unit is a Workflow, so the row reads no CronJob."""
    return cluster


def _item(store: InMemoryRoadmapStore, number: int = 1) -> Item:
    item = store.item(number)
    assert item is not None
    return item


def _record(store: InMemoryRoadmapStore, number: int = 1) -> dict[str, str]:
    return {
        str(key): value
        for key, value in _item(store, number).job_record.items()
        if value is not None
    }


def _name(store: InMemoryRoadmapStore, number: int = 1) -> str:
    return job_name_of(STAGE_REPO, _item(store, number))


def _workflows(kube: FakeCluster) -> list[dict[str, Any]]:
    return kube.custom_objects.objects.get(WORKFLOWS, [])


def _creates(kube: FakeCluster, plural: str = "workflows") -> list[dict[str, Any]]:
    """The body of each create of a custom object of `plural`."""
    return [
        call[1]["body"]
        for call in kube.custom_objects.calls
        if call[0] == "create_namespaced_custom_object" and call[1]["plural"] == plural
    ]


def _deletes(kube: FakeCluster) -> list[str]:
    return [
        call[1]["name"]
        for call in kube.custom_objects.calls
        if call[0] == "delete_namespaced_custom_object" and call[1]["plural"] == "workflows"
    ]


def _listed(
    name: str,
    item: int,
    phase: str = "",
    *,
    exit_code: int | None = None,
    message: str = "",
    labels: bool = True,
) -> dict[str, Any]:
    """A stage Workflow as the API lists it: the labels of its item, its phase, and the exit code
    of the container `main` of its one pod. With no phase the Workflow has not ended. With no exit
    code the pod has none: a disruption or an init container ended it."""
    metadata: dict[str, Any] = {"name": name, "namespace": "devops"}
    if labels:
        metadata["labels"] = {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE, **stage_job_labels(REPO, item)}
    node: dict[str, Any] = {"type": "Pod", "startedAt": NOW.isoformat()}
    if exit_code is not None:
        node["outputs"] = {"exitCode": str(exit_code)}
    status: dict[str, Any] = {"phase": phase, "message": message, "nodes": {name: node}}
    return {"metadata": metadata, "status": status}


def _hold(kube: FakeCluster, workflow: dict[str, Any]) -> None:
    kube.custom_objects.objects.setdefault(WORKFLOWS, []).append(workflow)


def _check_out(
    store: InMemoryRoadmapStore,
    number: int,
    job: str,
    *,
    deadline: datetime = NOW + timedelta(hours=3),
    marks: dict[StageRecordKey, str] | None = None,
) -> None:
    store.set_marks(
        _item(store, number),
        {
            StageRecordKey.JOB: job,
            StageRecordKey.JOB_AT: (NOW - timedelta(minutes=30)).isoformat(),
            StageRecordKey.JOB_DEADLINE: deadline.isoformat(),
            **(marks or {}),
        },
    )


class RoundSnapshotStore(InMemoryRoadmapStore):
    """The store of a lane round as `GitHubRoadmapStore` keeps it: `items` answers from the
    listing that the round read first, a read of one item answers from the issue now, and a write
    of an item puts the written item in the listing. `write_behind` is a write of another process,
    such as a stage Job, that the listing does not see."""

    def __init__(self, repo: str) -> None:
        super().__init__(repo=repo)
        self.listing: dict[int, Item] | None = None

    def take_listing(self) -> None:
        self.listing = {item.number: item for item in super().items()}

    def items(self, *, milestone: int | None = None) -> list[Item]:
        return (
            [
                self.listing[item.number]
                if (self.listing is not None and item.number in self.listing)
                else item
                for item in super().items(milestone=milestone)
            ]
            if self.listing is None or milestone is not None
            else list(self.listing.values())
        )

    def issues(self) -> list[Any]:
        issues = super().issues()
        if self.listing is None:
            return issues
        by_num = {item.number: item for item in self.listing.values()}
        return [
            issue.model_copy(update={"body": by_num[issue.number].body})
            if issue.number in by_num
            else issue
            for issue in issues
        ]

    def set_marks(self, item: Item, marks: Any, **kwargs: Any) -> None:
        super().set_marks(item, marks, **kwargs)
        self._keep(item.number)

    def set_field(self, item: Item, *args: Any, **kwargs: Any) -> None:
        super().set_field(item, *args, **kwargs)
        self._keep(item.number)

    def write_behind(self, number: int, marks: dict[StageRecordKey, str | None]) -> None:
        item = super().item(number)
        assert item is not None
        InMemoryRoadmapStore.set_marks(self, item, marks)

    def _keep(self, number: int) -> None:
        written = super().item(number)
        if self.listing is not None and written is not None:
            self.listing[number] = written


def _poll(store: InMemoryRoadmapStore, *, now: datetime = NOW) -> tuple[Any, ...]:
    from devops_cli.k8s.cluster_job_api import ClusterJobs
    from devops_cli.roadmap.checkout import recover_checkouts

    return recover_checkouts(store, repo=STAGE_REPO, jobs=ClusterJobs(), now=now)


def _pending(minutes: int = 0) -> str:
    return json.dumps({"branch": BRANCH, "time": (NOW - timedelta(minutes=minutes)).isoformat()})


def _pod_log(kube: FakeCluster, job: str, text: str) -> None:
    """The pod of Job `job` and the tail of its log: the pod ran."""
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job}-x1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = text


def _branches(repo: StageRepo) -> list[str]:
    return sorted(repo.origin_git("branch", "--format=%(refname:short)").split())


def _left_out(result: Any, number: int) -> LeftOutKind | None:
    return next((left.kind for left in result.plan.left_out if left.number == number), None)


def _round(store: InMemoryRoadmapStore, repo: StageRepo, *, now: datetime = NOW) -> Any:
    return run_stage_round(store, repo=STAGE_REPO, source=repo.clone, now=now)


def _counted(result: str, failure: str = "none") -> float:
    assert _OTLP is not None
    return counter_value(
        _OTLP,
        SERVICE_STAGE_JOBS_TOTAL.name,
        {"repo": STAGE_REPO, "result": result, "class": failure},
    )


# ── The row ───────────────────────────────────────────────────────────────────


def test_the_row_is_a_status_lane_submit_on_the_status_clone_and_no_model_lane_row() -> None:
    """The row calls no model: the stage Job does. It runs on the status lane, after implement
    and watch, so a long model-lane round never holds back a submit (#4559)."""
    cadence = STAGE_ROW.cadence
    assert (
        [row.name for row in NO_MODEL_ROWS],
        [row.name for row in MODEL_ROWS],
        STAGE_ROW.needs_clone,
        STAGE_ROW.first_run_due,
        None if cadence is None else cadence(RoadmapConfig()).interval_minutes,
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
        ["refine", "alternatives"],
        True,
        True,
        37,
    )


def test_the_row_makes_no_model_call_and_no_model_clone(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_stageable(store)

    def refused(*_: Any, **__: Any) -> Any:
        raise AssertionError("the stage row reached the model")

    monkeypatch.setattr("devops_cli.ai.client.factory.get_task_model", refused)
    monkeypatch.setattr(run, "model_clone", refused)

    outcome = STAGE_ROW.runner(store=store, repo=STAGE_REPO, clone_path=stage_repo.clone)

    assert (outcome, len(_workflows(kube))) == (JobOutcome(queue=1), 1)


def test_a_pod_sends_zero_and_then_one_for_the_stage_job_that_it_counts(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    otlp: FakeCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In a cluster pod, `increase()` loses a count that no point of 0 comes before (#11126)."""
    monkeypatch.setenv(CONST_K8S_SERVICE_HOST_ENV, "192.0.2.10")
    seed_stageable(store)

    _round(store, stage_repo)

    labels = {"repo": STAGE_REPO, "result": "created", "class": "none"}
    assert otlp.points(SERVICE_STAGE_JOBS_TOTAL.name) == [(labels, 0.0), (labels, 1.0)]
    assert SERVICE_STAGE_JOBS_TOTAL.name not in GLOBAL_METRICS.export_prometheus_text()


def test_a_round_with_no_repository_is_refused_before_any_request(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    with pytest.raises(RoadmapStageError, match="no repository"):
        run_stage_round(store, repo="", source=stage_repo.clone, now=NOW)

    assert kube.custom_objects.calls == []


def test_the_jobs_setting_refuses_0() -> None:
    with pytest.raises(ValueError, match="jobs"):
        RoadmapConfig.model_validate({"stage": {"jobs": 0}})


# ── The submit ────────────────────────────────────────────────────────────────


def test_a_round_with_2_jobs_creates_one_for_the_item_with_none_and_none_for_a_running_item(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    """Item A has a running Job of another plan key, item B has none: the Job list is the lock."""
    config(roadmap={"stage": {"jobs": 2}})
    seed_stageable(store)
    seed_stageable(store, "fix(roadmap): the job drops a label")
    _hold(kube, _listed(OTHER_KEY_JOB, 1))

    result = _round(store, stage_repo)

    (created,) = _creates(kube)
    assert (
        result.created,
        created["metadata"]["name"],
        _record(store, 2)["stage.job"],
        "stage.job" in _record(store, 1),
        _deletes(kube),
    ) == ((_name(store, 2),), _name(store, 2), _name(store, 2), False, [])


def test_the_jobs_limit_counts_the_running_stage_jobs_of_every_repository(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """`roadmap.stage.jobs` is the most stage Jobs that run at once in the cluster: each one gets
    its own `service.instance.id` and holds 1 by default until #6319 and #4563 (#6364). A Job of
    another repository is no Job to recover."""
    seed_stageable(store)
    other = RepoRef("example/other")
    labels = {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE, **stage_job_labels(other, 3)}
    _hold(
        kube,
        {
            "metadata": {
                "name": "devops-cli-stage-other-3-0000000000",
                "namespace": "devops",
                "labels": labels,
            },
            "status": {"conditions": []},
        },
    )

    result = _round(store, stage_repo)

    assert (result.created, result.recovered, _deletes(kube), result.running) == ((), (), [], 1)


def test_a_waiting_fix_job_goes_before_a_new_stage_job(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    config: Callable[..., Path],
) -> None:
    """With one place for a model Job, a fix-checks Job of a repository of `service.repos` that
    waits suspended within its wait limit holds it: the round creates no stage Job (#5027,
    #6018)."""
    config(roadmap={"model_jobs": 1}, service={"repos": [STAGE_REPO]})
    seed_stageable(store)
    _hold(
        kube,
        {
            "metadata": {
                "name": "devops-cli-fix-checks-roadmap-9-0123456789",
                "namespace": "devops",
                "labels": {
                    "app.kubernetes.io/managed-by": "devops-cli",
                    "app.kubernetes.io/component": "roadmap-fix-checks",
                    OWNER_LABEL: REPO.owner_label,
                    REPO_LABEL: REPO.repo_label,
                },
                "annotations": {CREATED_AT_ANNOTATION: str(int(time.time()))},
            },
            "spec": {"suspend": True},
        },
    )

    result = _round(store, stage_repo)

    assert (result.created, _creates(kube)) == ((), [])


def test_a_round_with_1_job_and_a_running_job_creates_none(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    seed_stageable(store, "fix(roadmap): the job drops a label")
    _hold(kube, _listed(OTHER_KEY_JOB, 1))

    result = _round(store, stage_repo)

    assert (result.created, _creates(kube), "stage.job" in _record(store, 2)) == ((), [], False)


def test_a_repeated_submit_of_the_same_item_and_plan_key_gets_409_and_makes_no_second_job(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """A Job of the same name that the list did not show, as a create between the list and the
    create makes: the API refuses the create, and the round takes the Job as its own."""
    seed_stageable(store)
    _hold(kube, _listed(_name(store), 1, labels=False))

    result = _round(store, stage_repo)

    assert (
        result.created,
        result.existed,
        len(_workflows(kube)),
        _record(store)["stage.job"],
        _counted("existed"),
    ) == ((), (_name(store),), 1, _name(store), 1.0)


def test_the_check_out_is_written_before_the_create(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    seen: list[tuple[str | None, str | None, bool, str | None]] = []
    create = kube.custom_objects.create_namespaced_custom_object

    def spy(*args: Any, **kwargs: Any) -> Any:
        item = _item(store)
        record = item.job_record
        seen.append(
            (
                record.get(StageRecordKey.JOB),
                record.get(StageRecordKey.JOB_AT),
                record.get(StageRecordKey.JOB_DEADLINE) is not None,
                item.owner,
            )
        )
        return create(*args, **kwargs)

    kube.custom_objects.create_namespaced_custom_object = spy  # type: ignore[method-assign]

    _round(store, stage_repo)

    assert seen == [(_name(store), NOW.isoformat(), True, CONST_ROADMAP_OWNER_SERVICE)]


def test_a_failed_create_releases_the_check_out_and_the_claim(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(403, "Forbidden"))

    with pytest.raises(ClusterJobError, match="HTTP 403"):
        _round(store, stage_repo)

    record = _record(store)
    assert (
        [key for key in ("stage.job", "stage.job_at", "stage.job_deadline") if key in record],
        _item(store).owner,
    ) == ([], None)


def test_a_refused_create_writes_one_failed_line_with_a_class_that_is_no_infra_cut(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A policy refusal of the create (HTTP 403) is a fault of the configuration, not of the
    infrastructure. The attempt writes its one `failed` line, so the grade counts it (#9575)."""
    seed_stageable(store)
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(403, "Forbidden"))

    with (
        caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"),
        pytest.raises(ClusterJobError, match="HTTP 403"),
    ):
        _round(store, stage_repo)

    assert [
        (fields["job"], fields["item"], fields["result"], fields["class"], fields["infra"])
        for fields in result_fields(caplog)
    ] == [("stage", "#1", "failed", "refused_tool", "false")]
    assert [fields["unit"] for fields in result_fields(caplog)] == [_name(store)]


def test_a_submission_makes_a_workflow_of_the_template_and_no_job(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """The `spec` of the Workflow holds only the reference to WorkflowTemplate `roadmap-stage` and
    the arguments, as the admission policy of the Service allows. The Workflow has the unit name
    and the labels and annotations of ADR 0022, and the round makes no Job (#6594)."""
    seed_stageable(store)

    _round(store, stage_repo)

    (workflow,) = _creates(kube)
    metadata = workflow["metadata"]
    arguments = {p["name"]: p["value"] for p in workflow["spec"]["arguments"]["parameters"]}
    assert (
        _creates(kube, "jobs"),
        workflow["kind"],
        metadata["name"],
        set(workflow["spec"]),
        workflow["spec"]["workflowTemplateRef"],
        "ownerReferences" in metadata,
        metadata["labels"],
        metadata["annotations"],
        arguments,
        _counted("created"),
    ) == (
        [],
        "Workflow",
        _name(store),
        {"workflowTemplateRef", "arguments"},
        {"name": "roadmap-stage"},
        False,
        {
            "app.kubernetes.io/name": "devops-cli-job",
            "app.kubernetes.io/component": "roadmap-stage",
            "app.kubernetes.io/part-of": "devops-cli-stack",
            "app.kubernetes.io/managed-by": "devops-cli",
            "roadmap.devops-cli/owner": REPO.owner_label,
            "roadmap.devops-cli/repo": REPO.repo_label,
            "roadmap.devops-cli/item": "1",
        },
        {
            "roadmap.devops-cli/repository": REPO.key,
            "roadmap.devops-cli/branch": BRANCH,
            "roadmap.devops-cli/worktree": str(stage_repo.clone),
        },
        {
            "repo": STAGE_REPO,
            "repository": REPO.key,
            "owner": REPO.owner_label,
            "name": REPO.repo_label,
            "lock": ".".join(REPO.path_parts),
            "item": "1",
            "deadline": _record(store)["stage.job_deadline"],
            "branch": BRANCH,
            "worktree": str(stage_repo.clone),
        },
        1.0,
    )


def test_a_round_with_a_running_job_inside_its_deadline_deletes_nothing_and_keeps_the_check_out(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1))

    result = _round(store, stage_repo)

    assert (result.recovered, _deletes(kube), _creates(kube), _record(store)["stage.job"]) == (
        (),
        [],
        [],
        _name(store),
    )


def test_the_round_plans_only_and_runs_none_of_the_cleanup_reads(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cleanup row judges the closed items, the orphans and the closed plans (#5026): a round
    of the stage row calls none of the three reads, and an old orphan of a New item stays."""
    from devops_cli.roadmap.stage import stage as stage_module

    called: list[str] = []
    for name in ("_reconcile", "_orphans", "_rejections"):
        monkeypatch.setattr(stage_module, name, lambda *a, _n=name, **k: called.append(_n))
    seed_stageable(store)
    store.set_marks(
        _item(store),
        {
            StageRecordKey.PENDING: json.dumps(
                {"branch": BRANCH, "time": (NOW - timedelta(hours=2)).isoformat()}
            )
        },
    )
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    result = _round(store, stage_repo)

    assert (called, result.plan.removals, result.plan.rejections) == ([], (), ())


def test_the_orphan_rule_runs_before_any_create(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """An old orphan of item A keeps its branch (#5499) and its pending mark (#6668), and A gets
    its Job."""
    seed_stageable(store)
    store.set_marks(
        _item(store),
        {
            StageRecordKey.PENDING: json.dumps(
                {"branch": BRANCH, "time": (NOW - timedelta(hours=2)).isoformat()}
            )
        },
    )
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    result = _round(store, stage_repo)

    assert (
        stage_repo.origin_git("branch", "--format=%(refname:short)").split(),
        "stage.pending" in _record(store),
        result.created,
    ) == (sorted([BRANCH, "main"]), True, (_name(store),))


# ── The poll recovery ─────────────────────────────────────────────────────────


def test_a_check_out_that_names_the_job_of_another_item_deletes_nothing_and_writes_nothing(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """The record block is text of the issue, which its author can edit. A check-out on item 2
    that names the running Job of item 1 with a past deadline leaves that Job running: the round
    and the poll act on a Job only for the item that its label names."""
    seed_stageable(store)
    seed_stageable(store, "fix(roadmap): the job drops a label")
    _check_out(store, 1, _name(store, 1))
    _hold(kube, _listed(_name(store, 1), 1))
    _check_out(store, 2, _name(store, 1), deadline=NOW - timedelta(hours=1))

    result = _round(store, stage_repo)
    recovered = _poll(store)

    assert (
        _deletes(kube),
        result.recovered,
        recovered,
        _record(store, 1)["stage.job"],
        _record(store, 2)["stage.job"],
        "stage.job_result" in _record(store, 2),
        "stage.failed_at" in _record(store, 2),
    ) == ([], (), (), _name(store, 1), _name(store, 1), False, False)


def test_a_check_in_after_the_round_read_its_items_is_no_recovery_and_keeps_the_draft(
    stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """The poll reads its items once, before it lists the Jobs. A Job that published its draft
    and checked in between the two is no Job to recover, and the poll frees nothing: the branch
    of its draft stays."""
    store = RoundSnapshotStore(STAGE_REPO)
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name, marks={StageRecordKey.PENDING: _pending()})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    store.take_listing()
    check_in = JobCheckIn(job=name, result="staged", time=NOW)
    store.write_behind(
        1,
        {
            StageRecordKey.PR: "5",
            StageRecordKey.BRANCH: BRANCH,
            StageRecordKey.PENDING: None,
            StageRecordKey.JOB: None,
            StageRecordKey.JOB_AT: None,
            StageRecordKey.JOB_DEADLINE: None,
            StageRecordKey.JOB_RESULT: check_in.record,
        },
    )
    _hold(kube, _listed(name, 1, "Succeeded"))

    recovered = _poll(store)
    result = _round(store, stage_repo)

    assert (
        recovered,
        result.recovered,
        _counted("succeeded"),
        _branches(stage_repo),
        _record(store)["stage.pr"],
        _end(store),
    ) == ((), (), 0.0, sorted(["main", BRANCH]), "5", (name, "staged"))


def test_an_orphan_of_a_counted_end_keeps_the_failure_ledger_and_the_item_waits(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """The poll keeps the branch (#5499) and its pending mark (#6668) of a recovered Ready item,
    and keeps the failure marks and the count of the item: the item waits for its class, and the
    count grows."""
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name, marks={StageRecordKey.PENDING: _pending(10)})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)
    _hold(kube, _listed(name, 1, "Failed", message=DEADLINE_MESSAGE))
    _pod_log(kube, name, "The stage Job planned item #1.")

    _poll(store)
    result = _round(store, stage_repo)
    again = _round(store, stage_repo, now=NOW + timedelta(minutes=10))

    record = _record(store)
    assert (
        _branches(stage_repo),
        "stage.pending" in record,
        record["stage.failed_class"],
        record["stage.plan_defects"],
        result.created,
        again.created,
        _left_out(again, 1),
    ) == (sorted([BRANCH, "main"]), True, "timeout", "1", (), (), LeftOutKind.FAILED_LATELY)


def test_a_free_eviction_with_an_orphan_keeps_its_count(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store), marks={StageRecordKey.PENDING: _pending(10)})
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    _poll(store)
    _round(store, stage_repo)

    assert (_branches(stage_repo), json.loads(_record(store)["stage.evictions"])["count"]) == (
        sorted([BRANCH, "main"]),
        1,
    )


def test_a_job_that_ended_after_it_published_its_plan_checks_in_as_succeeded(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    github_api: GitHubApiFake,
) -> None:
    """A SIGTERM during the last check-in write ends the pod with 143 after the publish. The item
    holds its draft, so the end is no failure and logs no failed result line."""
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name, marks={StageRecordKey.PR: "5", StageRecordKey.BRANCH: BRANCH})
    _hold(kube, _listed(name, 1, "Failed", exit_code=143))
    _pod_log(kube, name, "SIGTERM")
    github_api.route(
        "GET",
        f"/repos/{STAGE_REPO}/pulls/5",
        github_json({"state": "open", "draft": True, "merged": False}),
    )

    recovered = _poll(store)

    record = _record(store)
    assert (
        [found.result for found in recovered],
        [key for key in record if key.startswith("stage.failed")],
        "stage.plan_defects" in record,
        _end(store),
        _counted("succeeded"),
    ) == (["succeeded"], [], False, (name, "succeeded"), 1.0)


def _end(store: InMemoryRoadmapStore) -> tuple[str | None, str | None]:
    raw = _item(store).job_record.get(StageRecordKey.JOB_RESULT)
    if not raw:
        return (None, None)
    check_in = JobCheckIn.model_validate_json(raw)
    return (check_in.job, check_in.result)


@pytest.mark.parametrize(
    ("exit_code", "result"),
    [
        pytest.param(None, "evicted", id="no-exit-code-of-main"),
        pytest.param(1, "failed", id="main-exit-1"),
    ],
)
def test_a_failed_workflow_ends_evicted_with_no_exit_code_of_main_and_failed_with_exit_1(
    store: InMemoryRoadmapStore,
    kube: FakeCluster,
    exit_code: int | None,
    result: str,
) -> None:
    """Argo reads only the exit code of `main`, which runs `publish`. A Workflow that a disruption
    or an init container ended has none, and the row ends it as an eviction. A `main` that exited
    1 is a failure of the item (#6594)."""
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name)
    _hold(kube, _listed(name, 1, "Failed", exit_code=exit_code))

    recovered = _poll(store)

    failure = _record(store).get("stage.failed_class", "none")
    assert (
        [(found.number, found.result) for found in recovered],
        _end(store),
        _counted(result, failure),
    ) == ([(1, result)], (name, result), 1.0)


def test_a_missing_job_is_evicted_freed_and_submitted_again_at_once(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store))

    recovered = _poll(store)
    result = _round(store, stage_repo)

    record = _record(store)
    assert (
        [(r.number, r.result) for r in recovered],
        _end(store),
        "stage.failed_at" in record,
        json.loads(record["stage.evictions"])["count"],
        result.created,
        record["stage.job"],
        _counted("evicted"),
    ) == ([(1, "gone")], (_name(store), "gone"), False, 1, (_name(store),), _name(store), 1.0)


def _evicted_pod(kube: FakeCluster, job: str, message: str) -> None:
    """The one pod of Job `job`, which the kubelet evicted with `message`."""
    evicted = pod(
        f"{job}-x1", namespace="devops", phase="Failed", reason="Evicted", message=message
    )
    evicted.metadata.labels = {WORKFLOW_POD_SELECTOR_LABEL: job}
    kube.core.answers["list_namespaced_pod"] = [evicted]


def test_a_storage_limit_eviction_is_limit_reached_and_uses_no_free_eviction(
    store: InMemoryRoadmapStore, kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """The kubelet evicted the pod over its own volume limit (#7078). A new run fills the same
    volume, so the first such eviction of a body is the failure of the attempt, as for implement."""
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name)
    _hold(kube, _listed(name, 1))
    _evicted_pod(kube, name, 'Usage of EmptyDir volume "work" exceeds the limit "1Gi".')

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        recovered = _poll(store)

    record = _record(store)
    assert (
        [found.result for found in recovered],
        record["stage.failed_class"],
        "stage.evictions" in record,
        _counted("evicted", "limit_reached"),
        [(fields["unit"], fields["class"]) for fields in result_fields(caplog)],
    ) == (["evicted"], "limit_reached", False, 1.0, [(name, "limit_reached")])


def test_a_node_pressure_eviction_stays_a_free_eviction(
    store: InMemoryRoadmapStore, kube: FakeCluster
) -> None:
    """A node that is low on a resource is no limit of the pod, so the eviction stays free."""
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name)
    _hold(kube, _listed(name, 1))
    _evicted_pod(kube, name, "The node was low on resource: memory.")

    _poll(store)

    record = _record(store)
    assert (
        json.loads(record["stage.evictions"])["count"],
        "stage.failed_class" in record,
        _counted("evicted", "limit_reached"),
    ) == (1, False, 0.0)


def test_the_fourth_eviction_on_one_body_counts_as_a_failure(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    first = _round(store, stage_repo)
    for _ in range(4):
        _workflows(kube).clear()
        _poll(store)
        _round(store, stage_repo)

    record = _record(store)
    assert (
        first.created,
        record["stage.failed_class"],
        "stage.plan_defects" in record,
        "stage.job" in record,
        _counted("evicted"),
        _counted("evicted", "ci_infra"),
    ) == ((_name(store),), "ci_infra", False, False, 3.0, 1.0)


def test_a_job_failed_by_its_deadline_records_deadline_and_counts(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1, "Failed", message=DEADLINE_MESSAGE))
    _pod_log(kube, _name(store), "The stage Job planned item #1.")

    _poll(store)

    record = _record(store)
    assert (
        _end(store),
        record["stage.failed_class"],
        record["stage.failed_error"],
        record["stage.plan_defects"],
        _deletes(kube),
        _counted("deadline", "timeout"),
    ) == ((_name(store), "deadline"), "timeout", "deadline", "1", [], 1.0)


def test_a_job_whose_pod_never_ran_before_its_deadline_is_ci_infra_and_does_not_count(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """A pod that waited for its image or a node until the deadline has no log: the end is an
    outage of the cluster, not a plan that is too large."""
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1, "Failed", message=DEADLINE_MESSAGE))

    _poll(store)

    record = _record(store)
    assert (
        _end(store),
        record["stage.failed_class"],
        "stage.plan_defects" in record,
        _counted("deadline", "ci_infra"),
    ) == ((_name(store), "deadline"), "ci_infra", False, 1.0)


def test_a_failed_job_of_a_provider_outage_waits_and_does_not_count_toward_a_split(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    """Only the ends that point at the size of the plan count toward the split: `timeout` and
    `plan_defect`. An outage gets the failure marks and the wait of its class."""
    seed_stageable(store)
    name = _name(store)
    _check_out(store, 1, name)
    _hold(kube, _listed(name, 1, "Failed", exit_code=1))
    _pod_log(kube, name, "AIClientError: HTTP 503 ServiceUnavailable")

    _poll(store)

    record = _record(store)
    assert (record["stage.failed_class"], "stage.plan_defects" in record) == ("provider", False)


def test_a_job_that_runs_past_its_recorded_deadline_is_deleted_and_records_deadline(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store), deadline=NOW - timedelta(minutes=20))
    _hold(kube, _listed(_name(store), 1))
    _pod_log(kube, _name(store), "The stage Job planned item #1.")

    _poll(store)

    assert (_deletes(kube), _end(store), _record(store)["stage.failed_class"]) == (
        [_name(store)],
        (_name(store), "deadline"),
        "timeout",
    )


def test_the_result_line_of_a_job_that_left_none_names_the_job(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The Service writes the result line of a stage Job that failed with no check-in, and the
    field `unit` holds the name of the Job (#6260)."""
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1, "Failed", exit_code=137))

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _poll(store)

    assert [fields["unit"] for fields in result_fields(caplog)] == [_name(store)]


def test_a_job_failed_by_its_pod_failure_policy_with_no_check_in_is_failed_by_its_exit_code(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1, "Failed", exit_code=137))

    _poll(store)

    assert (_end(store), _record(store)["stage.failed_class"], _counted("failed", "oom")) == (
        (_name(store), "failed"),
        "oom",
        1.0,
    )


def test_a_succeeded_job_with_a_lost_check_in_is_freed_with_no_failure(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1, "Succeeded"))
    stage_repo.push_branch(BRANCH, author=STAGE_NAME)

    _poll(store)

    record = _record(store)
    assert (
        _end(store),
        [key for key in record if key.startswith("stage.failed")],
        "stage.job" in record,
        _item(store).owner,
    ) == ((_name(store), "succeeded"), [], False, None)


def test_a_failed_job_is_deleted_only_when_the_failure_wait_of_its_item_ended(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    seed_stageable(store)
    _check_out(store, 1, _name(store))
    _hold(kube, _listed(_name(store), 1, "Failed", exit_code=1))

    _poll(store)
    waiting = _round(store, stage_repo, now=NOW + timedelta(minutes=30))
    deleted_while_waiting = list(_deletes(kube))
    after = _round(store, stage_repo, now=NOW + timedelta(hours=2))

    (job,) = _workflows(kube)
    assert (
        waiting.created,
        deleted_while_waiting,
        _deletes(kube),
        after.created,
        job.get("status"),
    ) == ((), [], [_name(store)], (_name(store),), None)


def test_the_third_counted_end_on_one_body_returns_the_item_to_new_and_asks_for_a_split(
    store: InMemoryRoadmapStore, stage_repo: StageRepo, kube: FakeCluster
) -> None:
    from devops_cli.roadmap.stage.stage import plan_body_hash

    seed_stageable(store)
    _check_out(
        store,
        1,
        _name(store),
        marks={
            StageRecordKey.PLAN_DEFECTS: "2",
            StageRecordKey.PLAN_DEFECTS_BODY: plan_body_hash(_item(store)),
        },
    )
    _hold(kube, _listed(_name(store), 1, "Failed", message=DEADLINE_MESSAGE))
    _pod_log(kube, _name(store), "The stage Job planned item #1.")

    _poll(store)

    record = _record(store)
    (comment,) = [c.body for c in store.comments_on(1)]
    assert (
        _item(store).status,
        "stage.plan_defects" in record,
        "stage.job" in record,
        comment.startswith(CONST_ROADMAP_STAGE_COMMENT_MARKER),
        "split" in comment,
        _creates(kube),
    ) == ("New", False, False, True, True, [])


def test_stage_jobs_setting_and_submit_docstring_state_current_reason() -> None:
    """`roadmap.stage.jobs` and `stage_submit` state the per-Job instance id and owner-decision
    prerequisites rather than the obsolete one-model-tier claim (#6364)."""
    from devops_cli.config.settings import RoadmapStageConfig
    from devops_cli.roadmap.stage import stage_submit

    description = str(RoadmapStageConfig.model_fields["jobs"].description)
    docstring = stage_submit.__doc__ or ""

    for text in (description, docstring):
        assert "one model tier" not in text
        assert "service.instance.id" in text


def test_stage_jobs_setting_names_shared_github_request_budget() -> None:
    """`roadmap.stage.jobs` names the shared `service.github_requests_per_hour` budget (#9798)."""
    from devops_cli.config.settings import RoadmapStageConfig

    description = str(RoadmapStageConfig.model_fields["jobs"].description)
    assert "service.github_requests_per_hour" in description
    assert "each Job holds its own GitHub request budget" not in description
    assert "do not share the request windows" not in description


def test_stage_submit_counts_attempts_and_resets_after_staged(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Stage check-out writes `stage.attempts=1`, increments to `2` after failure, and resets
    to `0` on `staged` so the next attempt writes `attempt=1` (#7077)."""
    import logging

    from devops_cli.roadmap.stage.stage import StageApplied, StageAttempt, StagePlan, StageResult
    from devops_cli.roadmap.stage.stage_job import finish_stage_job
    from tests.support.roadmap_job_result import result_fields

    seed_stageable(store)
    _round(store, stage_repo)
    assert _record(store)[StageRecordKey.ATTEMPTS] == "1"
    name1 = _record(store)[StageRecordKey.JOB]

    # Fail attempt 1 via poll recovery -> logs attempt=1, leaves stage.attempts="1"
    _hold(kube, _listed(name1, 1, "Failed", message=DEADLINE_MESSAGE))
    _pod_log(kube, name1, "The stage Job planned item #1.")
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _poll(store)
    fields1 = result_fields(caplog)
    assert len(fields1) == 1
    assert fields1[0]["attempt"] == "1"
    assert _record(store)[StageRecordKey.ATTEMPTS] == "1"

    # Attempt 2: check-out increments stage.attempts to "2"; staged check-in logs attempt=2 and resets to "0"
    caplog.clear()
    store.set_marks(
        _item(store),
        {
            StageRecordKey.FAILED_AT: None,
            StageRecordKey.FAILED_ERROR: None,
            StageRecordKey.FAILED_CLASS: None,
            StageRecordKey.FAILED_STEP: None,
        },
    )
    _round(store, stage_repo)
    assert _record(store)[StageRecordKey.ATTEMPTS] == "2"
    name2 = _record(store)[StageRecordKey.JOB]
    plan = StagePlan(STAGE_REPO, "a" * 40, attempts=(StageAttempt(1, plan_calls=1),))
    applied = StageApplied(staged=(1,), pulls=((1, 99),))
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        finish_stage_job(
            store,
            repo=STAGE_REPO,
            item=1,
            job=name2,
            windows=None,
            plan=plan,
            applied=applied,
            now=NOW,
            known=True,
        )
    fields2 = result_fields(caplog)
    assert len(fields2) == 1
    assert fields2[0]["attempt"] == "2"
    assert fields2[0]["result"] == StageResult.STAGED.value
    assert _record(store)[StageRecordKey.ATTEMPTS] == "0"


def test_stage_job_without_checkout_writes_no_attempt_key(
    store: InMemoryRoadmapStore, caplog: pytest.LogCaptureFixture
) -> None:
    """A stage Job started by a person with no check-out (`known=False`) writes no `attempt` key
    on its result line (#7077)."""
    import logging

    from devops_cli.roadmap.stage.stage import StageApplied, StageAttempt, StagePlan
    from devops_cli.roadmap.stage.stage_job import finish_stage_job
    from tests.support.roadmap_job_result import result_fields

    seed_stageable(store)
    plan = StagePlan(STAGE_REPO, "a" * 40, attempts=(StageAttempt(1, plan_calls=1),))
    applied = StageApplied(staged=(1,), pulls=((1, 101),))
    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        finish_stage_job(
            store,
            repo=STAGE_REPO,
            item=1,
            job=None,
            windows=None,
            plan=plan,
            applied=applied,
            now=NOW,
            known=False,
        )
    fields = result_fields(caplog)
    assert len(fields) == 1
    assert "attempt" not in fields[0]


def test_stage_round_skips_submission_and_claim_while_service_poll_paused(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `is_service_poll_paused()` is True, `run_stage_round` submits zero Workflows and
    claims zero items; once resumed (False), it claims and submits normally (#7820)."""
    seed_stageable(store)
    paused = True
    monkeypatch.setattr(
        "devops_cli.roadmap.stage.stage_submit.is_service_poll_paused", lambda: paused
    )

    paused_result = _round(store, stage_repo)
    assert paused_result.created == ()
    assert _creates(kube) == []
    assert "stage.job" not in _record(store, 1)

    paused = False
    resumed_result = _round(store, stage_repo)
    assert len(resumed_result.created) == 1
    assert len(_creates(kube)) == 1
    assert "stage.job" in _record(store, 1)


def test_stage_round_stops_submit_when_pause_activates_mid_round(
    store: InMemoryRoadmapStore,
    stage_repo: StageRepo,
    kube: FakeCluster,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When maintenance pause activates after target selection and before claim, `_submit`
    skips claim and creates no Workflow (#7820)."""
    seed_stageable(store)
    states = iter((False, True))
    monkeypatch.setattr(
        "devops_cli.roadmap.stage.stage_submit.is_service_poll_paused",
        lambda: next(states, True),
    )

    result = _round(store, stage_repo)

    assert (result.created, _creates(kube), "stage.job" in _record(store, 1)) == ((), [], False)
