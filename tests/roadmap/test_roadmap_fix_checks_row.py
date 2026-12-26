"""The fix-checks units that the watch row starts (#5027): one Job from CronJob
`devops-cli-runner` for each due head and check, a 409 for a second create, the shared limit of the
model Jobs with the fix Jobs first, the report of an ended Job, and the next attempt of a round that
did not judge the work.

The Kubernetes API is faked at its edge, and the CronJob template is the committed manifest
`k8s/devops/cronjob-runner.yaml`.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.config.constants import (
    CONST_K8S_SERVICE_HOST_ENV,
    CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS,
)
from devops_cli.config.settings import RoadmapImplementConfig, load_settings
from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.k8s import ClusterJobError, ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    COMPONENT_LABEL,
    JOB_NAME_LABEL,
    JOB_NAME_LABEL_VALUE,
    MANAGED_BY_LABEL,
    MANAGED_BY_LABEL_VALUE,
    OUTCOME_ANNOTATION,
    RUNNER_TEMPLATE,
    RUNNER_TEMPLATES,
    stage_job_labels,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.failure import ACTION_BY_CLASS, FailureAction, FailureClass
from devops_cli.roadmap.fix_checks_row import (
    OUTCOME_NONE,
    FixDue,
    UnitRecord,
    conflict_unit_ended,
    fix_checks_deadline,
    fix_unit,
    is_lost,
    result_of,
    run_fix_checks_round,
    unit_records,
)
from devops_cli.roadmap.job_launcher import launch, model_slots, runner_job
from devops_cli.roadmap.steps.fix_checks import restart_marks
from devops_cli.roadmap.stores.store import (
    FixChecksRecordKey,
    FixConflictRecordKey,
    ItemField,
)
from devops_cli.telemetry.instruments import SERVICE_FIX_CHECKS_JOBS_TOTAL
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.kubernetes import FakeCluster, api_exception, pod, status, terminated
from tests.support.fakes.otlp import FakeCollector, counter_value
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.job_templates import cronjob_template
from tests.support.paths import REPO_ROOT
from tests.support.roadmap_job_result import result_fields, result_lines
from tests.support.roadmap_run import NOW

JOBS = ("batch", "v1", "jobs")
CRONJOBS = ("batch", "v1", "cronjobs")
REPO = "example/project"
HEAD = "a" * 40
CHECK = "Static Analysis"
DUE = FixDue(pull=7, head=HEAD, check=CHECK, item=5)
PLANNED_LINE = json.dumps(
    {
        "job": "fix_checks",
        "repo": REPO,
        "pull": 7,
        "result": "planned",
        "reason": "Plan: repair",
    }
)
STOPPED_LINE = json.dumps(
    {
        "job": "fix_checks",
        "repo": REPO,
        "pull": 7,
        "result": "stopped",
        "reason": "Hard cap reached (5 rounds)",
    }
)


_OTLP: FakeCollector | None = None


@pytest.fixture(autouse=True)
def _collector(otlp: FakeCollector) -> None:
    """Each test reads the fix-checks counter of its own round from the OTLP export."""
    global _OTLP
    _OTLP = otlp


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [cronjob_template(t) for t in RUNNER_TEMPLATES]
    return cluster


def _jobs(kube: FakeCluster) -> list[dict[str, Any]]:
    return kube.custom_objects.objects.get(JOBS, [])


def _container(job: dict[str, Any]) -> dict[str, Any]:
    container: dict[str, Any] = job["spec"]["template"]["spec"]["containers"][0]
    return container


def _env(job: dict[str, Any]) -> dict[str, str]:
    return {entry["name"]: entry.get("value", "") for entry in _container(job).get("env", [])}


def _round(due: tuple[FixDue, ...] = (DUE,), *, at: Any = NOW) -> Any:
    by_pull = {item.pull: item.head for item in due}
    return run_fix_checks_round(
        REPO,
        due,
        now=at,
        jobs=ClusterJobs(),
        head_of=lambda pull: by_pull.get(pull, HEAD),
    )


def _end(job: dict[str, Any], condition: str = "Complete", *, at: Any = NOW) -> None:
    job["status"] = {
        "conditions": [{"type": condition, "status": "True", "lastTransitionTime": at.isoformat()}],
    }


def _model_job(name: str, component: str) -> dict[str, Any]:
    """A model Job of another row that has not ended."""
    return {
        "metadata": {
            "name": name,
            "namespace": "devops",
            "labels": {
                JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
                MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
                COMPONENT_LABEL: component,
            },
        },
        "spec": {},
        "status": {},
    }


def _count(result: str) -> float:
    assert _OTLP is not None
    return counter_value(
        _OTLP, SERVICE_FIX_CHECKS_JOBS_TOTAL.name, {"repo": REPO, "result": result}
    )


# ── The unit ─────────────────────────────────────────────────────────────────────────────


def test_a_due_unit_in_mode_plan_gives_one_job_of_the_runner_template_with_no_confirm(
    kube: FakeCluster,
) -> None:
    result = _round()

    (job,) = _jobs(kube)
    labels = job["metadata"]["labels"]
    assert (result.created, job["metadata"]["name"]) == (
        (RepoRef(REPO).unit_name(ServiceRow.FIX_CHECKS, f"7:{HEAD}:{CHECK}", 5),),
        RepoRef(REPO).unit_name(ServiceRow.FIX_CHECKS, f"7:{HEAD}:{CHECK}", 5),
    )
    assert _container(job)["args"] == [
        "roadmap",
        "step",
        "fix-checks",
        "--repo",
        REPO,
        "--pull",
        "7",
        "--head",
        HEAD,
        "--check",
        CHECK,
    ]
    assert (
        labels[COMPONENT_LABEL],
        labels["roadmap.devops-cli/item"],
        "implement-repo" in labels,
        _env(job)["OTEL_SERVICE_NAME"],
        _env(job)["DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY"],
        _container(job)["resources"]["requests"]["cpu"],
        job["spec"]["activeDeadlineSeconds"],
        job["spec"].get("suspend", False),
    ) == (
        "roadmap-fix-checks",
        "5",
        False,
        "roadmap-fix-checks",
        REPO,
        "500m",
        fix_checks_deadline(load_settings().roadmap.implement),
        False,
    )


def test_mode_on_runs_the_step_with_confirm(kube: FakeCluster, config: Callable[..., Path]) -> None:
    config(roadmap={"fix_checks": {"mode": "on"}})

    _round()

    (job,) = _jobs(kube)
    assert _container(job)["args"][-1] == "--confirm"


def test_mode_off_sends_no_request_to_the_cluster(
    kube: FakeCluster, config: Callable[..., Path]
) -> None:
    config(roadmap={"fix_checks": {"mode": "off"}})

    result = _round()

    assert (result.created, kube.custom_objects.calls) == ((), [])


def test_a_second_round_of_the_same_head_and_check_creates_no_second_job(
    kube: FakeCluster,
) -> None:
    _round()
    second = _round()

    assert (len(_jobs(kube)), second.created, second.queued) == (1, (), ())


def test_a_second_create_of_the_same_unit_gets_409(kube: FakeCluster) -> None:
    unit = fix_unit(REPO, DUE, attempt=1, confirm=False, suspend=False, now=NOW)
    launch(ClusterJobs(), unit)

    with pytest.raises(ClusterJobExistsError, match="exists"):
        launch(ClusterJobs(), unit)
    assert len(_jobs(kube)) == 1


def test_launch_creates_the_job_of_runner_job_with_a_memory_limit_equal_to_its_request(
    kube: FakeCluster,
) -> None:
    """The probe of the Job creates sends `runner_job`, so `launch` must create that Job, keeping
    the resources of its CronJob template (#7422, #10536)."""
    unit = fix_unit(REPO, DUE, attempt=1, confirm=False, suspend=False, now=NOW)

    launch(ClusterJobs(), unit)

    (created,) = _jobs(kube)
    resources = _container(created)["resources"]
    assert (
        created["spec"],
        resources["requests"]["memory"],
        resources["limits"]["memory"],
    ) == (
        runner_job(cronjob_template(RUNNER_TEMPLATE), unit)["spec"],
        "1Gi",
        "2Gi",
    )


def test_a_new_head_is_a_new_unit(kube: FakeCluster) -> None:
    """After the Job of the old head ends, the new head of the pull request gets its own unit."""
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"{PLANNED_LINE}\n"
    moved = FixDue(pull=7, head="b" * 40, check=CHECK, item=5)

    result = _round((moved,))

    assert (len(_jobs(kube)), len(result.created)) == (2, 1)


def test_a_pod_sends_zero_and_then_one_for_the_ended_fix_checks_job(
    kube: FakeCluster, otlp: FakeCollector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In a cluster pod, `increase()` loses a count that no point of 0 comes before (#11126)."""
    monkeypatch.setenv(CONST_K8S_SERVICE_HOST_ENV, "192.0.2.10")
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"{PLANNED_LINE}\n"
    otlp.clear()

    _round(())

    labels = {"repo": REPO, "result": "planned"}
    assert otlp.points(SERVICE_FIX_CHECKS_JOBS_TOTAL.name) == [(labels, 0.0), (labels, 1.0)]
    assert SERVICE_FIX_CHECKS_JOBS_TOTAL.name not in GLOBAL_METRICS.export_prometheus_text()


# ── The model limit ──────────────────────────────────────────────────────────────────────


def test_a_fix_job_with_no_free_place_waits_suspended_and_holds_the_place_of_a_new_job(
    kube: FakeCluster, config: Callable[..., Path]
) -> None:
    config(service={"repos": [REPO]})
    kube.custom_objects.objects[JOBS] = [
        _model_job("devops-cli-implement-project-1-abc123", "roadmap-implement"),
        _model_job("devops-cli-stage-project-2-0123456789", "roadmap-stage"),
    ]

    result = _round()

    fix = _jobs(kube)[-1]
    kube.custom_objects.objects[JOBS][0]["status"] = {
        "conditions": [{"type": "Complete", "status": "True"}]
    }
    slots = model_slots(ClusterJobs(), now=NOW)
    assert (result.queued, fix["spec"]["suspend"], slots.for_new, slots.for_fix) == (
        (fix["metadata"]["name"],),
        True,
        0,
        1,
    )


def test_the_round_resumes_the_waiting_fix_job_when_a_place_frees(
    kube: FakeCluster,
) -> None:
    kube.custom_objects.objects[JOBS] = [
        _model_job("devops-cli-implement-project-1-abc123", "roadmap-implement"),
        _model_job("devops-cli-stage-project-2-0123456789", "roadmap-stage"),
    ]
    _round()
    _end(_jobs(kube)[0])

    result = _round()

    fix = _jobs(kube)[-1]
    assert (result.resumed, fix["spec"]["suspend"], result.created) == (
        (fix["metadata"]["name"],),
        False,
        (),
    )


def test_a_waiting_fix_job_holds_no_place_in_mode_off(
    kube: FakeCluster, config: Callable[..., Path]
) -> None:
    config(service={"repos": [REPO]})
    kube.custom_objects.objects[JOBS] = [
        _model_job("devops-cli-implement-project-1-abc123", "roadmap-implement"),
        _model_job("devops-cli-stage-project-2-0123456789", "roadmap-stage"),
    ]
    _round()
    _end(_jobs(kube)[0])
    config(roadmap={"fix_checks": {"mode": "off"}})

    assert model_slots(ClusterJobs(), now=NOW).for_new == 1


def test_a_stage_job_counts_against_the_model_limit(kube: FakeCluster) -> None:
    other = RepoRef("example/other")
    job = _model_job("devops-cli-stage-other-3-0000000000", "roadmap-stage")
    job["metadata"]["labels"].update(stage_job_labels(other, 3))
    kube.custom_objects.objects[JOBS] = [job]

    slots = model_slots(ClusterJobs())

    assert (slots.limit, slots.running, slots.for_new) == (2, 1, 1)


# ── The report and the next attempt ──────────────────────────────────────────────────────


def test_an_ended_job_is_reported_once_with_the_result_of_its_result_line(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"Reading the checks\n{STOPPED_LINE}\n"
    before = _count("stopped")

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        first = _round()
        second = _round()

    lines = [r.getMessage() for r in caplog.records if "job=fix_checks" in r.getMessage()]
    (held,) = _jobs(kube)
    assert (
        first.reported,
        second.reported,
        held["metadata"]["annotations"][OUTCOME_ANNOTATION],
        _count("stopped") - before,
        len(lines),
        "result=stopped" in lines[0],
        "tokens=" not in lines[0],
        len(_jobs(kube)),
    ) == ({job["metadata"]["name"]: "stopped"}, {}, "stopped", 1, 1, True, True, 1)


def test_a_dry_run_writes_no_result_line_and_counts_planned(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """A Job of mode `plan` runs the step with no `--confirm`, and the step ends `planned`: it
    judged the pull request and repaired nothing. That is a dry run and no attempt, so the round
    writes no `roadmap job result:` line for it. It still writes the outcome on the Job and adds
    one to `devops_cli_service_fix_checks_jobs_total{result=\"planned\"}` (#8176)."""
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"Reading the checks\n{PLANNED_LINE}\n"
    before = _count("planned")

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        first = _round()
        second = _round()

    (held,) = _jobs(kube)
    assert (
        first.reported,
        second.reported,
        result_lines(caplog),
        _count("planned") - before,
        held["metadata"]["annotations"][OUTCOME_ANNOTATION],
    ) == ({job["metadata"]["name"]: "planned"}, {}, [], 1, "planned")


def test_an_ended_job_logs_tokens_from_its_result_line(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture, web: Any
) -> None:
    """When the Job result JSON carries `tokens`, `_report` logs `tokens=<n>` on the result line
    so `eval grades` reads efficiency for `fix_checks` (#7151)."""
    from devops_cli.roadmap.job_grade import GradeWindow
    from devops_cli.roadmap.job_grade_report import grade_report
    from devops_cli.server.json_logs import JsonLogFormatter
    from tests.support.fakes.loki import LokiFake
    from tests.support.roadmap_job_grades import LOKI_URL, SERVICE_STREAM

    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    repaired_with_tokens = json.dumps(
        {
            "job": "fix_checks",
            "repo": REPO,
            "pull": 7,
            "result": "repaired",
            "tokens": 123,
        }
    )
    kube.core.answers["read_namespaced_pod_log"] = f"{repaired_with_tokens}\n"

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        reported = _round().reported

    records = [r for r in caplog.records if "job=fix_checks" in r.getMessage()]
    loki = LokiFake()
    loki.push(SERVICE_STREAM, JsonLogFormatter().format(records[0]))
    loki.serve(web)
    grades = grade_report(GradeWindow.D7, None, LOKI_URL)
    row = next(w for w in grades.workflows if w.job == "fix_checks" and w.repo == REPO)

    assert (
        reported,
        len(records),
        "tokens=123" in records[0].getMessage(),
        row.efficiency is not None and row.efficiency.tokens_p50,
    ) == (
        {job["metadata"]["name"]: "repaired"},
        1,
        True,
        123.0,
    )


@pytest.mark.parametrize(
    ("printed", "klass", "infra"),
    [
        ({"result": "failed", "class": "provider"}, "provider", "true"),
        ({"result": "wait", "class": "ci_infra"}, "ci_infra", "true"),
        ({"result": "failed", "class": "no_change_in_fix"}, "no_change_in_fix", "false"),
        ({"result": "failed", "class": "mallory"}, "none", "false"),
        ({"result": "stopped"}, "none", "false"),
    ],
    ids=["provider", "wait", "no-change", "no-class-of-the-table", "no-class"],
)
def test_the_line_of_an_ended_job_holds_the_class_of_its_result_line(
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    printed: dict[str, str],
    klass: str,
    infra: str,
) -> None:
    """The result line of the step names the class of its failure in the key `class`, and the
    `roadmap job result:` line of the Job holds it, so the job grade leaves an infrastructure cut
    out of its ratio (#8188). The row reads the log as data: a text that is no class of the
    table gives no class."""
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    line = json.dumps({"job": "fix_checks", "repo": REPO, "pull": 7, **printed})
    kube.core.answers["read_namespaced_pod_log"] = f"Reading the checks\n{line}\n"

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round()

    (fields,) = result_fields(caplog)
    assert (fields["result"], fields["class"], fields["infra"], fields["unit"]) == (
        printed["result"],
        klass,
        infra,
        job["metadata"]["name"],
    )


@pytest.mark.parametrize(
    ("deadline", "pods", "result", "klass", "infra"),
    [
        (True, [], "deadline", "timeout", "false"),
        (False, [], "none", "ci_infra", "true"),
        (
            False,
            [pod("x1", "devops", statuses=[status("runner", terminated(137, "OOMKilled"))])],
            "none",
            "oom",
            "true",
        ),
        (
            False,
            [pod("x1", "devops", statuses=[status("runner", terminated(1, "Error"))])],
            "error",
            "none",
            "false",
        ),
    ],
    ids=["deadline", "no-pod", "killed-for-memory", "exit-1"],
)
def test_the_line_of_a_job_with_no_result_line_holds_the_class_of_its_end(
    kube: FakeCluster,
    caplog: pytest.LogCaptureFixture,
    deadline: bool,
    pods: list[Any],
    result: str,
    klass: str,
    infra: str,
) -> None:
    """A Job that left no result line has only its end (#8188). A `deadline` end is `timeout`. A
    `none` end takes the class of the end of its pod, as the implement report gives it: `oom` for
    a container that the kernel killed for its memory, else `ci_infra`. An `error` end is a
    command that exited 1, which is a fault of the job, so it holds no class and stays in the
    ratio."""
    _round()
    (job,) = _jobs(kube)
    _end(job, "Failed")
    if deadline:
        job["status"]["conditions"][0]["reason"] = "DeadlineExceeded"
    kube.core.answers["list_namespaced_pod"] = pods
    kube.core.answers["read_namespaced_pod_log"] = "Reading the checks\n"

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round()

    (fields,) = result_fields(caplog)
    assert (fields["result"], fields["class"], fields["infra"]) == (result, klass, infra)


@pytest.mark.parametrize("printed_by", ["publish", "prepare"])
def test_the_result_line_of_a_job_on_the_phases_is_read_from_publish_then_prepare(
    kube: FakeCluster, printed_by: str
) -> None:
    """`publish` prints the result of the round, and `prepare` prints it when it ended the round
    itself (#3700, #6690)."""
    _round()
    (job,) = _jobs(kube)
    _end(job)
    name = f"{job['metadata']['name']}-x1"
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            name,
            "devops",
            init_containers=("prepare", "agent"),
            containers=("publish",),
            init_statuses=[
                status("prepare", terminated(0)),
                status("agent", terminated(0)),
            ],
            statuses=[status("publish", terminated(0))],
        )
    ]
    kube.core.answers["read_namespaced_pod_log"] = {
        ("devops", name, phase): f"{PLANNED_LINE}\n" if phase == printed_by else "a phase\n"
        for phase in ("prepare", "agent", "publish")
    }

    assert _round().reported == {job["metadata"]["name"]: "planned"}


def test_a_job_with_no_result_line_is_none_and_gets_the_next_attempt_after_its_wait(
    kube: FakeCluster,
) -> None:
    _round()
    (first,) = _jobs(kube)
    _end(first, "Failed")
    kube.core.answers["list_namespaced_pod"] = []
    before = _count("none")

    early = _round(at=NOW + timedelta(seconds=CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS - 1))
    later = _round(at=NOW + timedelta(seconds=CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS))

    second = _jobs(kube)[-1]
    assert (
        early.reported,
        early.created,
        _count("none") - before,
        later.created,
        second["metadata"]["annotations"]["roadmap.devops-cli/attempt"],
        second["metadata"]["name"],
    ) == (
        {first["metadata"]["name"]: "none"},
        (),
        1,
        (second["metadata"]["name"],),
        "2",
        RepoRef(REPO).unit_name(ServiceRow.FIX_CHECKS, f"7:{HEAD}:{CHECK}#2", 5),
    )


def test_the_attempts_after_the_first_stop_at_the_continuations_of_an_item(
    kube: FakeCluster, config: Callable[..., Path]
) -> None:
    config(roadmap={"implement": {"continuations_per_item": 1}})
    kube.core.answers["list_namespaced_pod"] = []
    at = NOW
    for _ in range(3):
        _round(at=at)
        _end(_jobs(kube)[-1], "Failed", at=at)
        at += timedelta(days=1)

    assert len(_jobs(kube)) == 2


def test_a_command_that_exited_1_is_an_error_and_gets_no_next_attempt(
    kube: FakeCluster,
) -> None:
    """A typed stop, such as a refused checkout, exits 1 with no result line: a next attempt would
    stop the same way (#5027)."""
    _round()
    (job,) = _jobs(kube)
    _end(job, "Failed")
    name = job["metadata"]["name"]
    kube.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", "devops", statuses=[status("runner", terminated(1, "Error"))])
    ]
    kube.core.answers["read_namespaced_pod_log"] = "Could not fix checks on PR #7: refused\n"
    before = _count("error")

    first = _round()
    later = _round(at=NOW + timedelta(days=1))

    assert (
        first.reported,
        _count("error") - before,
        later.created,
        len(_jobs(kube)),
    ) == (
        {name: "error"},
        1,
        (),
        1,
    )


def test_a_job_with_a_result_line_ends_its_unit(kube: FakeCluster) -> None:
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"{PLANNED_LINE}\n"

    _round(at=NOW + timedelta(days=1))

    assert len(_jobs(kube)) == 1


def test_the_result_line_is_the_last_line_of_the_step() -> None:
    other = json.dumps({"job": "other", "result": "x"})
    assert (
        result_of(f"{PLANNED_LINE}\n{other}\nnot json {{\n"),
        result_of("no line\n"),
    ) == (
        "planned",
        None,
    )


# ── The deadline ─────────────────────────────────────────────────────────────────────────


def _template_implement() -> RoadmapImplementConfig:
    document = yaml.safe_load((REPO_ROOT / "k8s/devops/configmap.yaml").read_text("utf-8"))
    text = document["data"]["devops-cli.yaml"]
    return RoadmapImplementConfig.model_validate(yaml.safe_load(text)["roadmap"]["implement"])


@pytest.mark.parametrize("implement", [RoadmapImplementConfig(), _template_implement()])
def test_the_limits_of_a_fix_job_nest_under_the_cap(
    implement: RoadmapImplementConfig,
) -> None:
    """request < command < step < unit <= 14400 s, and the unit at least 300 s above the step,
    for the code defaults and for the values of the ConfigMap template."""
    deadline = fix_checks_deadline(implement)

    assert (
        implement.request_timeout_seconds
        < implement.command_timeout_seconds
        < implement.step_time_limit_seconds
        < deadline
        <= 14400
    )
    assert deadline - implement.step_time_limit_seconds >= 300


@pytest.mark.parametrize(
    ("values", "named"),
    [
        ({"step_time_limit_seconds": 13000}, "cap"),
        ({"command_timeout_seconds": 6000}, "command_timeout_seconds"),
        (
            {"request_timeout_seconds": 1900, "command_timeout_seconds": 1800},
            "request_timeout_seconds",
        ),
    ],
)
def test_limits_that_break_the_order_are_refused(values: dict[str, int], named: str) -> None:
    with pytest.raises(ConfigurationError, match=named):
        fix_checks_deadline(RoadmapImplementConfig(**values))


# ── The queue stays bounded (#6018) ──────────────────────────────────────────────────────

STOPPED_LINE = json.dumps(
    {
        "job": "fix_checks",
        "repo": REPO,
        "pull": 7,
        "result": "stopped",
        "reason": "Out of scope",
    }
)


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO)


def _stored_due(store: InMemoryRoadmapStore, due: FixDue | None = None) -> FixDue:
    """`due` of the item of the store, with the unit record that the watch row reads from it."""
    if due is None:
        number = store.seed_issue("Sample", fields={ItemField.PRIORITY: "P1-High"})
        return FixDue(pull=7, head=HEAD, check=CHECK, item=number)
    item = store.item(due.item)
    assert item is not None
    return replace(due, units=item.job_record.get(FixChecksRecordKey.UNITS))


def _stored_round(store: InMemoryRoadmapStore, due: FixDue, *, at: Any = NOW) -> Any:
    return run_fix_checks_round(
        REPO,
        (_stored_due(store, due),),
        now=at,
        jobs=ClusterJobs(),
        store=store,
        head_of=lambda _pull: due.head,
    )


def _fail_without_result(kube: FakeCluster, job: dict[str, Any], *, exit_status: int = 0) -> None:
    _end(job, "Failed")
    name = job["metadata"]["name"]
    statuses = [status("runner", terminated(exit_status, "Error"))] if exit_status else []
    kube.core.answers["list_namespaced_pod"] = [pod(f"{name}-x1", "devops", statuses=statuses)]
    kube.core.answers["read_namespaced_pod_log"] = "no result line\n"


def test_the_item_record_keeps_the_attempt_when_the_ttl_deletes_the_job(
    kube: FakeCluster, config: Callable[..., Path], store: InMemoryRoadmapStore
) -> None:
    """In mode `on`, the round writes the attempt, the outcome and the next allowed time of the
    unit in the item record, so the next attempt after the TTL of the Job is 2, not 1 again."""
    config(roadmap={"fix_checks": {"mode": "on"}})
    due = _stored_due(store)
    _stored_round(store, due)
    _fail_without_result(kube, _jobs(kube)[0])
    _stored_round(store, due, at=NOW + timedelta(seconds=1))
    kube.custom_objects.objects[JOBS] = []

    result = _stored_round(store, due, at=NOW + timedelta(days=1))

    (second,) = _jobs(kube)
    assert (
        result.created,
        second["metadata"]["annotations"]["roadmap.devops-cli/attempt"],
    ) == (
        (RepoRef(REPO).unit_name(ServiceRow.FIX_CHECKS, f"7:{HEAD}:{CHECK}#2", due.item),),
        "2",
    )


def test_an_error_in_the_item_record_gets_no_job_after_the_ttl(
    kube: FakeCluster, config: Callable[..., Path], store: InMemoryRoadmapStore
) -> None:
    config(roadmap={"fix_checks": {"mode": "on"}})
    due = _stored_due(store)
    _stored_round(store, due)
    _fail_without_result(kube, _jobs(kube)[0], exit_status=1)
    _stored_round(store, due, at=NOW + timedelta(seconds=1))
    kube.custom_objects.objects[JOBS] = []

    result = _stored_round(store, due, at=NOW + timedelta(days=1))

    assert (result.created, result.queued, _jobs(kube)) == ((), (), [])


def test_mode_plan_writes_no_unit_record(kube: FakeCluster, store: InMemoryRoadmapStore) -> None:
    """Mode `plan` writes nothing to GitHub (ADR 0048): the record stays empty."""
    due = _stored_due(store)
    _stored_round(store, due)
    _fail_without_result(kube, _jobs(kube)[0])

    reported = _stored_round(store, due, at=NOW + timedelta(seconds=1))

    item = store.item(due.item)
    assert item is not None
    assert (
        list(reported.reported.values()),
        item.job_record.get(FixChecksRecordKey.UNITS),
    ) == (
        ["none"],
        None,
    )


def test_no_new_unit_while_a_fix_job_of_the_same_pull_request_lives(
    kube: FakeCluster,
) -> None:
    """A test shard that fails while the Job of the lint check of the same head runs gets no
    Job. It gets one after that Job ends with no repair."""
    shard = FixDue(pull=7, head=HEAD, check="Tests & Coverage (shard 1/4)", item=5)
    _round()
    held = _round((shard,))
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"{STOPPED_LINE}\n"

    after = _round((shard,), at=NOW + timedelta(minutes=5))

    assert (held.created, held.queued, len(after.created), len(_jobs(kube))) == (
        (),
        (),
        1,
        2,
    )


def test_a_refused_start_settles_only_the_pull_requests_with_a_fix_job(
    kube: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A round that a refused start ends names the pull requests whose fix Job lives or started,
    so the watch row tries only the others again in its next round (#11665)."""
    _round()
    started, refused = (FixDue(pull=pull, head=HEAD, check=CHECK, item=pull) for pull in (8, 9))
    create = kube.custom_objects.create_namespaced_custom_object

    def one_start(*args: Any, **kwargs: Any) -> Any:
        if len(_jobs(kube)) == 2:
            raise api_exception(500, "Refused")
        return create(*args, **kwargs)

    monkeypatch.setattr(kube.custom_objects, "create_namespaced_custom_object", one_start)
    settled: set[int] = set()

    with pytest.raises(ClusterJobError) as error:
        run_fix_checks_round(
            REPO,
            (DUE, started, refused),
            now=NOW,
            jobs=ClusterJobs(),
            head_of=lambda _pull: HEAD,
            settled=settled,
        )

    assert "HTTP 500 Refused" in str(error.value)
    assert settled == {DUE.pull, started.pull}


def test_a_head_that_github_does_not_give_leaves_only_its_pull_request_unsettled(
    kube: FakeCluster,
) -> None:
    """The round starts the Jobs of the other pull requests, and the watch row reads the checks of
    the unsettled one again in its next round (#11681)."""
    unread, moved = (FixDue(pull=pull, head=HEAD, check=CHECK, item=pull) for pull in (8, 9))
    settled: set[int] = set()

    def head_of(pull: int) -> str | None:
        if pull == unread.pull:
            raise GitHubOperationError("502 Bad Gateway", operation="get_pull_status")
        return None if pull == moved.pull else HEAD

    run_fix_checks_round(
        REPO, (unread, moved, DUE), now=NOW, jobs=ClusterJobs(), head_of=head_of, settled=settled
    )

    assert (settled, len(_jobs(kube))) == ({moved.pull, DUE.pull}, 1)


def test_a_round_that_is_off_settles_each_due_pull_request(kube: FakeCluster, config: Any) -> None:
    """With the mode `off` a due pull request keeps its backoff, so the watch row does not read its
    checks in each round."""
    config(roadmap={"fix_checks": {"mode": "off"}})
    settled: set[int] = set()

    run_fix_checks_round(REPO, (DUE,), now=NOW, jobs=ClusterJobs(), settled=settled)

    assert (settled, _jobs(kube)) == ({DUE.pull}, [])


def _wait_limit() -> timedelta:
    return timedelta(minutes=load_settings().roadmap.fix_checks.max_wait_minutes)


def _waiting_job(repo: str, *, at: Any = NOW) -> str:
    """Create a fix Job of `repo` that waits suspended, created at `at`."""
    unit = fix_unit(repo, DUE, attempt=1, confirm=False, suspend=True, now=at)
    return launch(ClusterJobs(), unit)


@pytest.mark.parametrize(("repo", "waiting"), [(REPO, 1), ("example/other", 0)])
def test_a_waiting_fix_job_holds_a_place_only_while_its_repository_is_in_service_repos(
    kube: FakeCluster, config: Callable[..., Path], repo: str, waiting: int
) -> None:
    config(service={"repos": [REPO]})
    _waiting_job(repo)

    slots = model_slots(ClusterJobs(), now=NOW)

    assert (len(slots.waiting), slots.for_new) == (waiting, 2 - waiting)


def test_a_fix_job_that_waits_longer_than_the_limit_is_deleted_with_a_log_line(
    kube: FakeCluster, config: Callable[..., Path], caplog: pytest.LogCaptureFixture
) -> None:
    """The round of any repository deletes a waiting fix Job older than
    `roadmap.fix_checks.max_wait_minutes`, also the Job of a repository that left
    `service.repos`, and the Job holds no place."""
    config(service={"repos": [REPO]})
    name = _waiting_job("example/other")
    late = NOW + _wait_limit() + timedelta(seconds=1)
    before = _count("expired")

    with caplog.at_level(logging.WARNING, logger="devops_cli.roadmap.fix_checks_row"):
        result = _round((), at=late)

    lines = [r.getMessage() for r in caplog.records if name in r.getMessage()]
    assert (result.expired, _jobs(kube), len(lines), _count("expired") - before) == (
        (name,),
        [],
        1,
        1,
    )


def test_a_fix_job_within_the_wait_limit_is_kept(kube: FakeCluster) -> None:
    name = _waiting_job(REPO)

    result = _round((), at=NOW + _wait_limit())

    assert (result.expired, [job["metadata"]["name"] for job in _jobs(kube)]) == (
        (),
        [name],
    )


def test_a_job_that_its_deadline_ended_has_its_own_outcome_and_no_next_attempt(
    kube: FakeCluster,
) -> None:
    _round()
    (job,) = _jobs(kube)
    job["status"] = {
        "conditions": [
            {
                "type": "Failed",
                "status": "True",
                "reason": "DeadlineExceeded",
                "lastTransitionTime": NOW.isoformat(),
            }
        ]
    }
    kube.core.answers["list_namespaced_pod"] = []
    before = _count("deadline")

    first = _round()
    later = _round(at=NOW + timedelta(days=1))

    assert (
        first.reported,
        _count("deadline") - before,
        later.created,
        len(_jobs(kube)),
    ) == (
        {job["metadata"]["name"]: "deadline"},
        1,
        (),
        1,
    )


def test_a_moved_head_skip_writes_no_result_line_and_counts_skipped(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """A Job that ended `skipped` with reason `Head has moved` emits no `roadmap job result:`
    line and adds one to `devops_cli_service_fix_checks_jobs_total{result=\"skipped\"}` (#6359)."""
    _round()
    (job,) = _jobs(kube)
    _end(job)
    skipped_line = json.dumps(
        {
            "job": "fix_checks",
            "repo": REPO,
            "pull": 7,
            "result": "skipped",
            "head": HEAD,
            "reason": "Head has moved",
        }
    )
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"{skipped_line}\n"
    store = InMemoryRoadmapStore(repo=REPO)
    item_num = store.seed_issue("Moved head item", fields={ItemField.PRIORITY: "P2-Medium"})
    job["metadata"]["labels"]["roadmap.devops-cli/item"] = str(item_num)
    before = _count("skipped")

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        reported = run_fix_checks_round(
            REPO,
            (FixDue(pull=7, head=HEAD, check=CHECK, item=item_num),),
            now=NOW,
            jobs=ClusterJobs(),
            store=store,
        )

    lines = [r.getMessage() for r in caplog.records if "job=fix_checks" in r.getMessage()]
    (held,) = _jobs(kube)
    assert (
        reported.reported,
        lines,
        _count("skipped") - before,
        held["metadata"]["annotations"][OUTCOME_ANNOTATION],
    ) == ({job["metadata"]["name"]: "skipped"}, [], 1, "skipped")


def test_the_round_reads_the_pull_request_head_and_skips_when_moved(
    kube: FakeCluster, github_api: Any
) -> None:
    """`run_fix_checks_round` re-reads the pull request head before creating a fix-checks Job and
    starts nothing when the pull request moved to another head (#6359)."""
    from tests.support.fakes.github import github_json

    github_api.route(
        "GET",
        f"/repos/{REPO}/pulls/{DUE.pull}",
        github_json(
            {
                "state": "open",
                "draft": True,
                "head": {"ref": "feat/5-x", "sha": "b" * 40},
            }
        ),
    )

    result = run_fix_checks_round(REPO, (DUE,), now=NOW, jobs=ClusterJobs())

    assert (result.created, result.queued, _jobs(kube)) == ((), (), [])
    assert [(r.method, r.url.path) for r in github_api.sent] == [
        ("GET", f"/repos/{REPO}/pulls/{DUE.pull}")
    ]


def test_fix_checks_result_line_holds_one_attempt_and_fix_checks_attempt(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """A fix-checks result line holds one `attempt` key and one `fix_checks_attempt` key (#7077)."""
    _round()
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    repaired_line = json.dumps({"job": "fix_checks", "repo": REPO, "pull": 7, "result": "repaired"})
    kube.core.answers["read_namespaced_pod_log"] = f"{repaired_line}\n"

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        _round()

    (line,) = [r.getMessage() for r in caplog.records if "job=fix_checks" in r.getMessage()]
    tokens = line.split()
    attempt_keys = [tok for tok in tokens if tok.startswith("attempt=")]
    repair_keys = [tok for tok in tokens if tok.startswith("fix_checks_attempt=")]
    assert attempt_keys == ["attempt=1"]
    assert repair_keys == ["fix_checks_attempt=1"]
    assert result_fields(caplog)[0]["first_pass"] == "true"


def test_fix_conflict_result_line_holds_one_attempt_and_fix_conflict_attempt(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    """A fix-conflict result line holds one `attempt` key and one `fix_conflict_attempt` key (#7077)."""
    from devops_cli.roadmap.fix_checks_row import FixConflictDue, run_fix_conflict_round

    conflict_due = FixConflictDue(pull=7, head=HEAD, base="b" * 40, item=5)
    run_fix_conflict_round(REPO, (conflict_due,), now=NOW, jobs=ClusterJobs())
    (job,) = _jobs(kube)
    _end(job)
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    resolved_line = json.dumps(
        {"job": "fix_conflict", "repo": REPO, "pull": 7, "result": "resolved"}
    )
    kube.core.answers["read_namespaced_pod_log"] = f"{resolved_line}\n"

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        run_fix_conflict_round(REPO, (conflict_due,), now=NOW, jobs=ClusterJobs())

    (line,) = [r.getMessage() for r in caplog.records if "job=fix_conflict" in r.getMessage()]
    tokens = line.split()
    attempt_keys = [tok for tok in tokens if tok.startswith("attempt=")]
    repair_keys = [tok for tok in tokens if tok.startswith("fix_conflict_attempt=")]
    assert attempt_keys == ["attempt=1"]
    assert repair_keys == ["fix_conflict_attempt=1"]
    assert result_fields(caplog)[0]["first_pass"] == "true"


# ── A lost round: the agent did not judge the work (#11284) ──────────────────────────────


def _end_with(kube: FakeCluster, job: dict[str, Any], *, at: Any = NOW, **printed: str) -> None:
    """End `job` at `at` with the result line of the step that holds `printed`."""
    _end(job, at=at)
    line = json.dumps({"job": "fix_checks", "repo": REPO, "pull": 7, **printed})
    kube.core.answers["list_namespaced_pod"] = [pod(f"{job['metadata']['name']}-x1", "devops")]
    kube.core.answers["read_namespaced_pod_log"] = f"{line}\n"


def _attempts(kube: FakeCluster) -> list[str]:
    return [job["metadata"]["annotations"]["roadmap.devops-cli/attempt"] for job in _jobs(kube)]


def _keyed(due: FixDue, attempt: int) -> str:
    """The name of the Job of attempt `attempt` of `due`."""
    key = f"7:{HEAD}:{CHECK}" if attempt == 1 else f"7:{HEAD}:{CHECK}#{attempt}"
    return RepoRef(REPO).unit_name(ServiceRow.FIX_CHECKS, key, due.item)


@pytest.mark.parametrize("klass", [None, *FailureClass])
def test_a_failed_round_gets_the_next_attempt_only_for_a_class_with_the_action_retry(
    kube: FakeCluster,
    config: Callable[..., Path],
    store: InMemoryRoadmapStore,
    caplog: pytest.LogCaptureFixture,
    klass: FailureClass | None,
) -> None:
    """A round that `failed` with a class whose action in `ACTION_BY_CLASS` is `retry` did not
    judge the work, so its unit gets the next attempt after the wait of the outcome `none`. Its
    line, its count and its annotation stay `failed` with the class. A round of another class, or
    of an agent that answered and changed nothing (no class), ends its unit (#11284)."""
    config(roadmap={"fix_checks": {"mode": "on"}})
    due = _stored_due(store)
    _stored_round(store, due)
    (first,) = _jobs(kube)
    _end_with(kube, first, result="failed", **({"class": klass.value} if klass else {}))
    before = _count("failed")
    retried = klass is not None and ACTION_BY_CLASS[klass] is FailureAction.RETRY

    with caplog.at_level(logging.INFO, logger="devops_cli.roadmap.job_result"):
        wait = timedelta(seconds=CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS)
        ended = _stored_round(store, due, at=NOW + timedelta(seconds=1))
        early = _stored_round(store, due, at=NOW + wait - timedelta(seconds=1))
        later = _stored_round(store, due, at=NOW + wait)

    (fields,) = result_fields(caplog)
    assert (ended.reported, early.created, later.created) == (
        {_keyed(due, 1): "failed"},
        (),
        (_keyed(due, 2),) if retried else (),
    )
    assert (
        fields["result"],
        fields["class"],
        _count("failed") - before,
        _jobs(kube)[0]["metadata"]["annotations"][OUTCOME_ANNOTATION],
    ) == ("failed", klass.value if klass else "none", 1, "failed")


@pytest.mark.parametrize(
    ("result", "klass"),
    [("wait", "ci_infra"), ("stopped", "ci_infra"), ("skipped", "head_moved")],
)
def test_another_result_ends_its_unit_also_with_a_class_that_has_the_action_retry(
    kube: FakeCluster,
    config: Callable[..., Path],
    store: InMemoryRoadmapStore,
    result: str,
    klass: str,
) -> None:
    config(roadmap={"fix_checks": {"mode": "on"}})
    due = _stored_due(store)
    _stored_round(store, due)
    _end_with(kube, _jobs(kube)[0], result=result, **{"class": klass})

    ended = _stored_round(store, due, at=NOW + timedelta(seconds=1))
    later = _stored_round(store, due, at=NOW + timedelta(days=1))

    assert (ended.reported, later.created) == ({_keyed(due, 1): result}, ())


@pytest.mark.parametrize("klass", [None, *FailureClass])
def test_a_no_result_round_is_lost_only_with_no_class_or_with_a_class_whose_action_is_retry(
    klass: FailureClass | None,
) -> None:
    """A Job with no result line is lost with no failure class or with a class whose action in
    `ACTION_BY_CLASS` is `retry`. A class with another action, such as `oom` with `raise_limit`,
    ends its unit and gets no next attempt (#11524)."""
    lost = klass is None or ACTION_BY_CLASS[klass] is FailureAction.RETRY
    unit = UnitRecord(attempt=2, outcome=OUTCOME_NONE, failure=klass)

    assert (is_lost(OUTCOME_NONE, klass), unit.goes_on(2)) == (lost, lost)


def test_a_restarted_unit_that_ended_for_its_memory_gets_the_next_attempt() -> None:
    unit = UnitRecord(attempt=2, outcome=OUTCOME_NONE, failure=FailureClass.OOM)

    assert unit.restarted().goes_on(2)


@pytest.mark.parametrize("report_after", [1, CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS])
def test_a_unit_that_ended_for_its_memory_gets_no_next_attempt(
    kube: FakeCluster, config: Callable[..., Path], store: InMemoryRoadmapStore, report_after: int
) -> None:
    """A Job that the kernel killed for its memory has the outcome `none` and the class `oom`, and
    creates no attempt 2, also when the round that reports it runs after the wait of a lost round
    (#11524)."""
    config(roadmap={"fix_checks": {"mode": "on"}})
    due = _stored_due(store)
    _stored_round(store, due)
    (job,) = _jobs(kube)
    _end(job, "Failed")
    name = job["metadata"]["name"]
    kube.core.answers["list_namespaced_pod"] = [
        pod(f"{name}-x1", "devops", statuses=[status("runner", terminated(137, "OOMKilled"))])
    ]
    kube.core.answers["read_namespaced_pod_log"] = "no result line\n"

    ended = _stored_round(store, due, at=NOW + timedelta(seconds=report_after))
    later = _stored_round(store, due, at=NOW + timedelta(days=1))
    item = store.item(due.item)
    assert item is not None
    [unit] = unit_records(item.job_record.get(FixChecksRecordKey.UNITS)).values()

    assert (ended.reported, later.created, len(_jobs(kube))) == (
        {_keyed(due, 1): "none"},
        (),
        1,
    )
    assert (unit.outcome, unit.failure, unit.retry_at, unit.goes_on(2)) == (
        OUTCOME_NONE,
        FailureClass.OOM,
        0,
        False,
    )


def test_the_lost_rounds_of_a_unit_stop_at_the_continuations_of_an_item(
    kube: FakeCluster, config: Callable[..., Path], store: InMemoryRoadmapStore
) -> None:
    config(roadmap={"fix_checks": {"mode": "on"}, "implement": {"continuations_per_item": 1}})
    due = _stored_due(store)
    at = NOW
    for _ in range(3):
        _stored_round(store, due, at=at)
        _end_with(kube, _jobs(kube)[-1], at=at, result="failed", **{"class": "provider"})
        _stored_round(store, due, at=at + timedelta(seconds=1))
        at += timedelta(days=1)

    assert _attempts(kube) == ["1", "2"]


@pytest.mark.parametrize(
    ("printed", "spent"),
    [({"result": "failed"}, 1), ({"result": "failed", "class": "provider"}, 2)],
    ids=["judged", "lost"],
)
def test_a_retry_of_a_person_gives_the_same_head_a_new_round_while_the_ended_jobs_are_kept(
    kube: FakeCluster,
    config: Callable[..., Path],
    store: InMemoryRoadmapStore,
    printed: dict[str, str],
    spent: int,
) -> None:
    """The cluster keeps an ended Job for 24 hours, and its name holds the attempt. So the retry
    keeps the number of the last attempt and starts the count again: the next Job starts at once
    with a new name, also before the wait of a lost round ends. The unit then has all its attempts,
    and its first wait is 30 minutes again (#11284)."""
    config(roadmap={"fix_checks": {"mode": "on"}, "implement": {"continuations_per_item": 1}})
    due = _stored_due(store)
    at = NOW
    for _ in range(spent):
        at += timedelta(days=1)
        _stored_round(store, due, at=at)
        _end_with(kube, _jobs(kube)[-1], at=at, **printed)
        _stored_round(store, due, at=at + timedelta(seconds=1))
    item = store.item(due.item)
    assert item is not None

    store.set_marks(item, restart_marks(item.job_record))

    at += timedelta(seconds=2)
    created = [_stored_round(store, due, at=at).created]
    _end_with(kube, _jobs(kube)[-1], at=at, result="failed", **{"class": "provider"})
    wait = CONST_ROADMAP_FIX_CHECKS_RETRY_SECONDS
    for seconds in (1, wait - 1, wait):
        created.append(_stored_round(store, due, at=at + timedelta(seconds=seconds)).created)
    _end_with(kube, _jobs(kube)[-1], at=at, result="failed", **{"class": "provider"})
    for days in (1, 2):
        created.append(_stored_round(store, due, at=at + timedelta(days=days)).created)
    assert created == [(_keyed(due, spent + 1),), (), (), (_keyed(due, spent + 2),), (), ()]


def test_conflict_unit_ended_reads_a_non_resolved_unit_record() -> None:
    """A non-resolved fix-conflict unit record of `<pull>:<base>:<head>` ends the conflict, also
    when `fix_conflict.key` holds the base commit that the step writes (#11584)."""
    base, head = "main", "b" * 40
    record = {
        FixConflictRecordKey.KEY: f"{'a' * 40}:{head}",
        FixConflictRecordKey.RESULT: "failed",
        FixConflictRecordKey.UNITS: json.dumps(
            {f"7:{base}:{head}": {"attempt": 1, "outcome": "failed"}}
        ),
    }

    assert conflict_unit_ended(record, 7, base, head, 2)


@pytest.mark.parametrize(
    ("key", "outcome"),
    [
        ("main:" + "b" * 40, "resolved"),
        ("a" * 40 + ":" + "b" * 40, "resolved"),
        ("main:" + "b" * 40, "no_conflict"),
        ("a" * 40 + ":" + "b" * 40, "no_conflict"),
    ],
    ids=["branch-resolved", "commit-resolved", "branch-none", "commit-none"],
)
def test_conflict_unit_ended_keeps_a_resolved_unit_record(key: str, outcome: str) -> None:
    """A resolved or no-conflict unit record is not ended, whatever `fix_conflict.key` holds
    (#11584)."""
    base, head = "main", "b" * 40
    record = {
        FixConflictRecordKey.KEY: key,
        FixConflictRecordKey.RESULT: "failed",
        FixConflictRecordKey.UNITS: json.dumps(
            {f"7:{base}:{head}": {"attempt": 1, "outcome": outcome}}
        ),
    }

    assert not conflict_unit_ended(record, 7, base, head, 2)


@pytest.mark.parametrize("base_value", ["main", "a" * 40], ids=["branch", "commit"])
def test_conflict_unit_ended_uses_no_key_when_no_unit_record(base_value: str) -> None:
    """`fix_conflict.key` and `fix_conflict.result` alone do not end a fix-conflict unit (#11584)."""
    base, head = "main", "b" * 40
    record = {
        FixConflictRecordKey.KEY: f"{base_value}:{head}",
        FixConflictRecordKey.RESULT: "failed",
    }

    assert not conflict_unit_ended(record, 7, base, head, 2)


@pytest.mark.parametrize("failure", [{}, {"failure": "mallory"}, {"failure": None}])
def test_a_unit_record_with_no_class_of_the_table_is_read(failure: dict[str, Any]) -> None:
    """The record of an earlier release holds no class, and a later one can hold a new class. Both
    records keep their units (#11284)."""
    text = json.dumps({"7:a:b": {"attempt": 2, "outcome": "failed", "retry_at": 0, **failure}})

    assert unit_records(text) == {"7:a:b": UnitRecord(attempt=2, outcome="failed")}
