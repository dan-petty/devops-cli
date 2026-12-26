"""The Kubernetes API calls of the Jobs that the roadmap Service creates (#2667).

The Kubernetes API is faked at its edge (`FakeCluster`). The CronJob template has the shape of the
runner template (`tests.support.job_templates`), not the values of a committed manifest.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from urllib3.exceptions import ProtocolError, ReadTimeoutError

from devops_cli.exceptions.k8s import ClusterJobError, ClusterJobExistsError, ClusterJobRefusedError
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.k8s.cluster_job_api import ClusterJobs, JobState, PodEnd, job_state
from devops_cli.k8s.service import KubernetesService
from tests.support.fakes.kubernetes import (
    NOW,
    FakeCluster,
    api_exception,
    pod,
    running,
    status,
    terminated,
    waiting,
)
from tests.support.job_templates import cronjob_template

JOBS = ("batch", "v1", "jobs")
CRONJOBS = ("batch", "v1", "cronjobs")


def _job(name: str, labels: dict[str, str] | None = None, *conditions: tuple[str, str]) -> Any:
    return {
        "metadata": {"name": name, "namespace": "devops", "labels": labels or {}},
        "status": {"conditions": [{"type": t, "status": s} for t, s in conditions]},
    }


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [cronjob_template(RUNNER_TEMPLATE)]
    return cluster


def _template_spec(kube: FakeCluster) -> dict[str, Any]:
    """The Job spec of the CronJob template, which a Job keeps where the caller gives no value."""
    spec: dict[str, Any] = kube.custom_objects.objects[CRONJOBS][0]["spec"]["jobTemplate"]["spec"]
    return spec


@pytest.mark.parametrize(
    ("conditions", "expected"),
    [
        ((), JobState.RUNNING),
        ((("Complete", "False"),), JobState.RUNNING),
        ((("Complete", "True"),), JobState.SUCCEEDED),
        ((("Failed", "True"),), JobState.FAILED),
        ((("Suspended", "True"),), JobState.RUNNING),
    ],
)
def test_a_job_has_ended_only_with_the_condition_complete_or_failed_set_true(
    conditions: tuple[tuple[str, str], ...], expected: JobState
) -> None:
    assert job_state(_job("devops-cli-runner-a", None, *conditions)) == expected


def test_a_job_that_has_no_status_yet_is_running() -> None:
    assert job_state({"metadata": {"name": "devops-cli-runner-a"}}) == JobState.RUNNING


def test_the_list_of_jobs_asks_the_api_for_the_labels_and_gives_name_and_state(
    kube: FakeCluster,
) -> None:
    kube.custom_objects.objects[JOBS] = [
        _job("devops-cli-runner-a", {"implement-repo": "aaaa"}, ("Failed", "True")),
        _job("devops-cli-runner-b", {"implement-repo": "bbbb"}),
        _job("devops-cli-runner-c", {"implement-repo": "aaaa"}),
        _job("devops-cli-runner-d"),
    ]

    listed = ClusterJobs().list_jobs({"implement-repo": "aaaa"})

    (call,) = [c for c in kube.custom_objects.calls if c[0] == "list_namespaced_custom_object"]
    assert (
        [(job.name, job.state) for job in listed],
        call[1]["label_selector"],
        call[1]["namespace"],
    ) == (
        [
            ("devops-cli-runner-a", JobState.FAILED),
            ("devops-cli-runner-c", JobState.RUNNING),
        ],
        "implement-repo=aaaa",
        "devops",
    )


def test_a_job_is_created_from_the_cronjob_with_the_args_env_and_labels_given(
    kube: FakeCluster,
) -> None:
    name = ClusterJobs().create(
        ["roadmap", "implement", "--item", "7"],
        template=RUNNER_TEMPLATE,
        env={"A_SETTING": "value"},
        labels={"implement-repo": "aaaa"},
    )

    (job,) = kube.custom_objects.objects[JOBS]
    (container,) = job["spec"]["template"]["spec"]["containers"]
    assert (
        name == job["metadata"]["name"],
        name.startswith("devops-cli-runner-"),
        container["args"],
        {"name": "A_SETTING", "value": "value"} in container["env"],
        job["metadata"]["labels"]["implement-repo"],
        job["metadata"]["namespace"],
    ) == (True, True, ["roadmap", "implement", "--item", "7"], True, "aaaa", "devops")


def test_a_job_takes_the_name_the_caller_chose(kube: FakeCluster) -> None:
    """The Service records the name on the item before it creates the Job."""
    name = ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE, name="devops-cli-runner-x")

    (job,) = kube.custom_objects.objects[JOBS]
    assert (name, job["metadata"]["name"]) == ("devops-cli-runner-x", "devops-cli-runner-x")


def test_a_missing_cronjob_is_an_error_that_names_it_and_creates_no_job(
    cluster: FakeCluster,
) -> None:
    with pytest.raises(ClusterJobError, match="CronJob devops/devops-cli-runner not found"):
        ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)

    assert JOBS not in cluster.custom_objects.objects


DIGEST = "sha256:" + "a" * 64


def _set_image(kube: FakeCluster, image: str) -> None:
    cronjob = kube.custom_objects.objects[CRONJOBS][0]
    (container,) = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][:1]
    container["image"] = image


@pytest.mark.parametrize(
    ("image", "digest"),
    [
        (f"ghcr.io/example/runner:latest@{DIGEST}", DIGEST),
        (f"ghcr.io/example/runner@{DIGEST}", DIGEST),
        ("ghcr.io/example/runner:latest", None),
        ("ghcr.io/example/runner", None),
    ],
)
def test_the_digest_of_the_template_is_the_text_after_the_at_sign_of_its_image(
    kube: FakeCluster, image: str, digest: str | None
) -> None:
    _set_image(kube, image)

    assert ClusterJobs().template_digest(RUNNER_TEMPLATE) == digest


def test_a_job_made_from_the_template_runs_the_digest_that_the_template_names(
    kube: FakeCluster,
) -> None:
    """The record of the Service is the digest of the template at the create: the Job has the
    same image."""
    _set_image(kube, f"ghcr.io/example/runner:latest@{DIGEST}")

    digest = ClusterJobs().template_digest(RUNNER_TEMPLATE)
    ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)

    (job,) = kube.custom_objects.objects[JOBS]
    (container,) = job["spec"]["template"]["spec"]["containers"][:1]
    assert container["image"].partition("@")[2] == digest


def test_the_digest_of_a_missing_cronjob_is_an_error_that_names_it(cluster: FakeCluster) -> None:
    with pytest.raises(ClusterJobError, match="CronJob devops/devops-cli-runner not found"):
        ClusterJobs().template_digest(RUNNER_TEMPLATE)


def test_the_digest_of_a_template_without_the_container_is_an_error(kube: FakeCluster) -> None:
    cronjob = kube.custom_objects.objects[CRONJOBS][0]
    cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]["name"] = "other"

    with pytest.raises(ClusterJobError, match="has no container runner"):
        ClusterJobs().template_digest(RUNNER_TEMPLATE)


def test_a_refusal_of_the_api_is_an_error_that_names_the_action_and_the_status(
    kube: FakeCluster,
) -> None:
    def refuse(*_: Any, **__: Any) -> Any:
        raise api_exception(403, "Forbidden")

    kube.custom_objects.create_namespaced_custom_object = refuse  # type: ignore[method-assign]

    with pytest.raises(ClusterJobError, match="create Job in namespace devops: HTTP 403 Forbidden"):
        ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)


def test_a_refused_list_of_jobs_is_an_error_that_names_the_status(kube: FakeCluster) -> None:
    def refuse(*_: Any, **__: Any) -> Any:
        raise api_exception(403, "Forbidden")

    kube.custom_objects.list_namespaced_custom_object = refuse  # type: ignore[method-assign]

    with pytest.raises(ClusterJobError, match="list Jobs in namespace devops: HTTP 403"):
        ClusterJobs().list_jobs({"implement-repo": "aaaa"})


def test_the_log_tail_is_read_from_the_pod_of_the_job(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = [pod("job-x-1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = "line 1\nline 2\n"

    tail = ClusterJobs().log_tail("job-x", 40)

    selector = next(c for c in kube.core.calls if c[0] == "list_namespaced_pod")[1]
    log = next(c for c in kube.core.calls if c[0] == "read_namespaced_pod_log")[1]
    assert (
        tail,
        selector["label_selector"],
        (log["name"], log["namespace"], log["tail_lines"]),
    ) == ("line 1\nline 2\n", "batch.kubernetes.io/job-name=job-x", ("job-x-1", "devops", 40))


@pytest.mark.parametrize(
    "written",
    ["\N{CHECK MARK} Took 1 item(s).\nline 2\n", b"\xe2\x9c\x93 Took 1 item(s).\nline 2\n"],
)
def test_the_log_tail_is_the_text_the_pod_wrote_with_real_line_breaks(
    kube: FakeCluster, written: str | bytes
) -> None:
    kube.core.answers["list_namespaced_pod"] = [pod("job-x-1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = written

    assert ClusterJobs().log_tail("job-x", 40) == "\N{CHECK MARK} Took 1 item(s).\nline 2\n"


def test_the_log_tail_replaces_a_byte_that_is_not_utf_8(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = [pod("job-x-1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = b"ok \xff done\n"

    assert ClusterJobs().log_tail("job-x", 40) == "ok \N{REPLACEMENT CHARACTER} done\n"


def test_a_job_with_no_pod_has_an_empty_log_tail(kube: FakeCluster) -> None:
    assert ClusterJobs().log_tail("job-x", 40) == ""


def test_a_listed_job_carries_its_start_time_its_deadline_and_its_annotations(
    kube: FakeCluster,
) -> None:
    started = _job("devops-cli-runner-a", {"implement-repo": "aaaa"})
    started["metadata"]["annotations"] = {"roadmap.devops-cli/progress-at": "1700000000"}
    started["spec"] = {"activeDeadlineSeconds": 3600}
    started["status"]["startTime"] = "2026-11-02T10:00:00Z"
    kube.custom_objects.objects[JOBS] = [
        started,
        _job("devops-cli-runner-b", {"implement-repo": "aaaa"}),
    ]

    first, second = ClusterJobs().list_jobs({"implement-repo": "aaaa"})

    assert (
        first.started,
        first.deadline,
        dict(first.annotations),
        second.started,
        second.deadline,
        dict(second.annotations),
    ) == (
        datetime(2026, 11, 2, 10, 0, tzinfo=UTC),
        3600,
        {"roadmap.devops-cli/progress-at": "1700000000"},
        None,
        None,
        {},
    )


def test_a_job_is_created_with_the_deadline_and_the_annotations_given(kube: FakeCluster) -> None:
    ClusterJobs().create(
        ["roadmap"],
        template=RUNNER_TEMPLATE,
        deadline=3600,
        annotations={"roadmap.devops-cli/progress-at": "1700000000"},
    )

    (job,) = kube.custom_objects.objects[JOBS]
    assert (
        job["spec"]["activeDeadlineSeconds"],
        job["metadata"]["annotations"],
    ) == (3600, {"roadmap.devops-cli/progress-at": "1700000000"})


def test_a_job_is_created_with_the_resources_given_and_keeps_the_other_values_of_the_template(
    kube: FakeCluster,
) -> None:
    ClusterJobs().create(
        ["roadmap"],
        template=RUNNER_TEMPLATE,
        resources={
            "requests": {"cpu": "1", "memory": "2Gi"},
            "limits": {"cpu": "1", "memory": "12Gi"},
        },
        env={"PYTEST_XDIST_AUTO_NUM_WORKERS": "1"},
    )

    (job,) = kube.custom_objects.objects[JOBS]
    (container,) = job["spec"]["template"]["spec"]["containers"]
    env = {entry["name"]: entry["value"] for entry in container["env"]}
    kept = _template_spec(kube)["template"]["spec"]["containers"][0]["resources"]
    assert (container["resources"], env["PYTEST_XDIST_AUTO_NUM_WORKERS"]) == (
        {
            "requests": {**kept["requests"], "cpu": "1", "memory": "2Gi"},
            "limits": {**kept["limits"], "cpu": "1", "memory": "12Gi"},
        },
        "1",
    )


def test_a_job_keeps_the_resources_of_the_template_when_the_caller_gives_none(
    kube: FakeCluster,
) -> None:
    ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)

    (job,) = kube.custom_objects.objects[JOBS]
    (container,) = job["spec"]["template"]["spec"]["containers"]
    template = _template_spec(kube)["template"]["spec"]["containers"][0]
    assert container["resources"] == template["resources"]


def test_a_job_keeps_the_deadline_of_the_template_when_the_caller_gives_none(
    kube: FakeCluster,
) -> None:
    ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)

    (job,) = kube.custom_objects.objects[JOBS]
    assert (job["spec"]["activeDeadlineSeconds"], "annotations" in job["metadata"]) == (
        _template_spec(kube)["activeDeadlineSeconds"],
        False,
    )


def test_a_patch_sets_the_deadline_and_merges_the_annotations_of_the_job(
    kube: FakeCluster,
) -> None:
    job = _job("devops-cli-runner-a", {"implement-repo": "aaaa"})
    job["metadata"]["annotations"] = {"kept": "yes", "roadmap.devops-cli/progress": "old"}
    job["spec"] = {"activeDeadlineSeconds": 3600, "backoffLimit": 0}
    kube.custom_objects.objects[JOBS] = [job]

    ClusterJobs().patch_job(
        "devops-cli-runner-a", deadline=5400, annotations={"roadmap.devops-cli/progress": "new"}
    )

    (patched,) = kube.custom_objects.objects[JOBS]
    (call,) = [c for c in kube.custom_objects.calls if c[0] == "patch_namespaced_custom_object"]
    assert (
        patched["spec"],
        patched["metadata"]["annotations"],
        call[1]["name"],
        call[1]["plural"],
    ) == (
        {"activeDeadlineSeconds": 5400, "backoffLimit": 0},
        {"kept": "yes", "roadmap.devops-cli/progress": "new"},
        "devops-cli-runner-a",
        "jobs",
    )


def test_a_patch_without_a_deadline_leaves_the_spec_alone(kube: FakeCluster) -> None:
    job = _job("devops-cli-runner-a")
    job["spec"] = {"activeDeadlineSeconds": 3600}
    kube.custom_objects.objects[JOBS] = [job]

    ClusterJobs().patch_job("devops-cli-runner-a", annotations={"a": "b"})

    (call,) = [c for c in kube.custom_objects.calls if c[0] == "patch_namespaced_custom_object"]
    assert call[1]["body"] == {"metadata": {"annotations": {"a": "b"}}}


def test_a_refused_patch_is_an_error_that_names_the_action_and_the_status(
    kube: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any, **__: Any) -> Any:
        raise api_exception(403, "Forbidden")

    monkeypatch.setattr(kube.custom_objects, "patch_namespaced_custom_object", refuse)

    with pytest.raises(ClusterJobError, match="patch Job in namespace devops: HTTP 403 Forbidden"):
        ClusterJobs().patch_job("devops-cli-runner-a", deadline=5400)


DEPLOYMENTS = ("apps", "v1", "deployments")
SERVICE_DIGEST = "sha256:" + "5" * 64


def _deployment(image: str) -> dict[str, Any]:
    return {
        "metadata": {"name": "roadmap-service", "namespace": "devops"},
        "spec": {"template": {"spec": {"containers": [{"name": "service", "image": image}]}}},
    }


def test_the_digest_of_a_deployment_is_the_text_after_the_at_of_its_container_image(
    cluster: FakeCluster,
) -> None:
    image = f"ghcr.io/example/devops-cli/service@{SERVICE_DIGEST}"
    cluster.custom_objects.objects[DEPLOYMENTS] = [_deployment(image)]

    assert ClusterJobs().deployment_digest("roadmap-service", "service") == SERVICE_DIGEST


def test_an_image_with_no_digest_gives_none(cluster: FakeCluster) -> None:
    cluster.custom_objects.objects[DEPLOYMENTS] = [
        _deployment("ghcr.io/example/devops-cli/service")
    ]

    assert ClusterJobs().deployment_digest("roadmap-service", "service") is None


def test_a_missing_deployment_and_a_missing_container_raise(cluster: FakeCluster) -> None:
    with pytest.raises(ClusterJobError, match="Deployment devops/roadmap-service not found"):
        ClusterJobs().deployment_digest("roadmap-service", "service")

    cluster.custom_objects.objects[DEPLOYMENTS] = [_deployment("ghcr.io/e/s@" + SERVICE_DIGEST)]
    with pytest.raises(ClusterJobError, match="no container sidecar"):
        ClusterJobs().deployment_digest("roadmap-service", "sidecar")


def test_a_refused_read_of_a_deployment_raises(
    cluster: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any, **__: Any) -> Any:
        raise api_exception(403, "Forbidden")

    monkeypatch.setattr(cluster.custom_objects, "get_namespaced_custom_object", refuse)

    with pytest.raises(ClusterJobError, match="read Deployment in namespace devops: HTTP 403"):
        ClusterJobs().deployment_digest("roadmap-service", "service")


def test_a_delete_removes_the_job_and_lets_the_garbage_collector_remove_its_pods(
    kube: FakeCluster,
) -> None:
    kube.custom_objects.objects[JOBS] = [_job("devops-cli-stage-a"), _job("devops-cli-stage-b")]

    ClusterJobs().delete_job("devops-cli-stage-a")

    (call,) = [c for c in kube.custom_objects.calls if c[0] == "delete_namespaced_custom_object"]
    assert (
        [job["metadata"]["name"] for job in kube.custom_objects.objects[JOBS]],
        call[1]["name"],
        call[1]["plural"],
        call[1]["namespace"],
        call[1]["propagation_policy"],
    ) == (["devops-cli-stage-b"], "devops-cli-stage-a", "jobs", "devops", "Background")


def test_a_delete_of_a_job_that_is_gone_is_no_error(kube: FakeCluster) -> None:
    ClusterJobs().delete_job("devops-cli-stage-gone")

    assert [c[0] for c in kube.custom_objects.calls] == ["delete_namespaced_custom_object"]


def test_a_refused_delete_is_an_error_that_names_the_action_and_the_status(
    kube: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any, **__: Any) -> Any:
        raise api_exception(403, "Forbidden")

    monkeypatch.setattr(kube.custom_objects, "delete_namespaced_custom_object", refuse)

    with pytest.raises(ClusterJobError, match="delete Job in namespace devops: HTTP 403 Forbidden"):
        ClusterJobs().delete_job("devops-cli-runner-a")


def test_a_create_of_a_job_that_exists_raises_the_exists_error_and_keeps_the_job(
    kube: FakeCluster,
) -> None:
    """The name of a stage Job comes from its inputs, so a second create of it gets 409 (#4559)."""
    from devops_cli.exceptions.k8s import ClusterJobExistsError

    jobs = ClusterJobs()
    jobs.create(["--version"], template=RUNNER_TEMPLATE, name="devops-cli-stage-a-1-0123456789")

    with pytest.raises(ClusterJobExistsError, match="exists already"):
        jobs.create(["--version"], template=RUNNER_TEMPLATE, name="devops-cli-stage-a-1-0123456789")
    assert len(kube.custom_objects.objects[JOBS]) == 1


def test_a_listed_job_carries_its_labels_and_the_reason_and_message_of_its_failure(
    kube: FakeCluster,
) -> None:
    """The Service reads the item of a stage Job from its labels, and the end of a failed Job
    from the reason and the message of its condition Failed (#4559)."""
    failed = _job("devops-cli-stage-a-1-0123456789", {"roadmap.devops-cli/item": "1"})
    failed["status"]["conditions"] = [
        {"type": "FailureTarget", "status": "True", "reason": "DeadlineExceeded"},
        {
            "type": "Failed",
            "status": "True",
            "reason": "DeadlineExceeded",
            "message": "Job was active longer than specified deadline",
        },
    ]
    kube.custom_objects.objects[JOBS] = [failed, _job("devops-cli-stage-a-2-0123456789")]

    listed = ClusterJobs().list_jobs({})

    assert [(job.labels, job.reason, job.message) for job in listed] == [
        (
            {"roadmap.devops-cli/item": "1"},
            "DeadlineExceeded",
            "Job was active longer than specified deadline",
        ),
        ({}, "", ""),
    ]


def test_the_end_of_a_job_pod_is_the_terminated_code_and_its_reason(kube: FakeCluster) -> None:
    """The report of an ended Job reads the terminated code of the pod of its Job (#3727)."""
    kube.core.answers["list_namespaced_pod"] = [
        pod("runner", namespace="devops", statuses=[status("runner", terminated(137, "OOMKilled"))])
    ]

    assert ClusterJobs().pod_end("devops-cli-stage-a-1") == PodEnd(137, "OOMKilled")


def test_the_end_of_an_evicted_pod_holds_the_reason_and_the_message_of_the_pod(
    kube: FakeCluster,
) -> None:
    """The kubelet evicted the pod for its home volume and killed it at the end of the grace
    period: the container says `Error`, and only the pod names the cause (#5960)."""
    message = 'Usage of EmptyDir volume "home" exceeds the limit "4Gi". '
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            "runner",
            namespace="devops",
            phase="Failed",
            reason="Evicted",
            message=message,
            statuses=[status("runner", terminated(137, "Error"))],
        )
    ]

    assert ClusterJobs().pod_end("devops-cli-stage-a-1") == PodEnd(137, "Error", "Evicted", message)


def test_the_end_uses_the_last_state_of_a_restarted_container(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = [
        pod(
            "runner",
            namespace="devops",
            statuses=[status("runner", running(), restarts=1, last=terminated(137))],
        )
    ]

    assert ClusterJobs().pod_end("devops-cli-stage-a-1") == PodEnd(137)


def test_the_end_has_no_exit_status_without_a_terminated_container(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = [
        pod("runner", namespace="devops", statuses=[status("runner", running())])
    ]

    assert ClusterJobs().pod_end("devops-cli-stage-a-1") == PodEnd()


def test_the_end_of_a_job_with_no_pod_is_empty(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = []

    assert ClusterJobs().pod_end("devops-cli-stage-a-1") == PodEnd()


def test_the_end_names_the_job_in_the_pod_selector(kube: FakeCluster) -> None:
    ClusterJobs().pod_end("devops-cli-stage-a-1")

    call = next(c for c in kube.core.calls if c[0] == "list_namespaced_pod")
    assert call[1]["label_selector"] == "batch.kubernetes.io/job-name=devops-cli-stage-a-1"


def test_the_end_raises_when_the_api_refuses(
    kube: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any, **__: Any) -> Any:
        raise api_exception(403, "Forbidden")

    monkeypatch.setattr(kube.core, "list_namespaced_pod", refuse)

    with pytest.raises(
        ClusterJobError, match="read the status of a Job pod in namespace devops: HTTP 403"
    ):
        ClusterJobs().pod_end("devops-cli-stage-a-1")


PHASE_LOGS = {
    ("devops", "job-x-1", name): f"{name} line\n" for name in ("prepare", "agent", "publish")
}


def _phase_pod(prepare: Any = None, agent: Any = None, publish: Any = None) -> Any:
    """The pod of a runner Job on the phases (#3700): the init containers `prepare` and `agent`
    and the container `publish`, with the state of each that has one."""
    inits = [status(n, s) for n, s in (("prepare", prepare), ("agent", agent)) if s is not None]
    return pod(
        "job-x-1",
        namespace="devops",
        init_containers=("prepare", "agent"),
        containers=("publish",),
        init_statuses=inits or None,
        statuses=[status("publish", publish)] if publish is not None else None,
    )


def test_the_log_of_a_one_container_pod_is_read_whatever_container_the_reader_names(
    kube: FakeCluster,
) -> None:
    """The pod of today's runner template runs every phase in one container (#6690)."""
    kube.core.answers["list_namespaced_pod"] = [pod("job-x-1", namespace="devops")]
    kube.core.answers["read_namespaced_pod_log"] = "every phase\n"

    tail = ClusterJobs().log_tail("job-x", 40, container="agent")

    log = next(c for c in kube.core.calls if c[0] == "read_namespaced_pod_log")[1]
    assert (tail, log.get("container")) == ("every phase\n", None)


def test_the_log_of_a_phase_pod_is_read_from_the_container_that_the_reader_names(
    kube: FakeCluster,
) -> None:
    kube.core.answers["list_namespaced_pod"] = [
        _phase_pod(terminated(0), terminated(0), terminated(0))
    ]
    kube.core.answers["read_namespaced_pod_log"] = PHASE_LOGS

    assert ClusterJobs().log_tail("job-x", 40, container="prepare") == "prepare line\n"


@pytest.mark.parametrize(
    ("states", "read"),
    [
        ((running(), waiting("PodInitializing"), waiting("PodInitializing")), "prepare"),
        ((terminated(0), running(), waiting("PodInitializing")), "agent"),
        ((terminated(0), terminated(0), running()), "publish"),
        ((terminated(0), terminated(137, "OOMKilled"), waiting("PodInitializing")), "agent"),
        ((terminated(0), terminated(0), terminated(0)), "publish"),
    ],
    ids=["prepare-runs", "agent-runs", "publish-runs", "agent-failed", "all-ended"],
)
def test_the_log_of_a_phase_pod_with_no_name_is_the_container_that_runs_or_ended_the_pod(
    kube: FakeCluster, states: tuple[Any, Any, Any], read: str
) -> None:
    """The deadline and the live view read the phase that runs: `prepare`, then `agent`, then
    `publish`. After the end, a report reads the container that failed, else the last one."""
    kube.core.answers["list_namespaced_pod"] = [_phase_pod(*states)]
    kube.core.answers["read_namespaced_pod_log"] = PHASE_LOGS

    assert ClusterJobs().log_tail("job-x", 40) == f"{read} line\n"


def test_a_phase_pod_that_has_not_started_a_container_has_an_empty_log(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = [_phase_pod()]
    kube.core.answers["read_namespaced_pod_log"] = PHASE_LOGS

    tail = ClusterJobs().log_tail("job-x", 40)

    assert (tail, [c for c in kube.core.calls if c[0] == "read_namespaced_pod_log"]) == ("", [])


@pytest.mark.parametrize(
    ("states", "end"),
    [
        (
            (terminated(0), terminated(137, "OOMKilled"), waiting("PodInitializing")),
            PodEnd(137, "OOMKilled"),
        ),
        ((terminated(1, "Error"), None, None), PodEnd(1, "Error")),
        ((terminated(0), terminated(0), terminated(0, "Completed")), PodEnd(0, "Completed")),
    ],
    ids=["agent-oom", "prepare-failed", "all-ended"],
)
def test_the_end_of_a_phase_pod_reads_the_init_containers_first(
    kube: FakeCluster, states: tuple[Any, Any, Any], end: PodEnd
) -> None:
    """An OOM kill of `agent` keeps its class: the end is the first container that failed, in
    the order that they ran, else the last one that ended (#3700)."""
    kube.core.answers["list_namespaced_pod"] = [_phase_pod(*states)]

    assert ClusterJobs().pod_end("job-x") == end


def _proxy_pod(container: str, unit: Any = None, proxy: Any = None) -> Any:
    """The pod of a Workflow unit with the sidecar `gateway-proxy`, which has the restart policy
    `Always`, and the container `container` with the state `unit` when given."""
    return pod(
        "wf-1-1",
        namespace="devops",
        containers=(container,),
        init_containers=("gateway-proxy",),
        sidecars=("gateway-proxy",),
        init_statuses=[status("gateway-proxy", proxy)] if proxy is not None else None,
        statuses=[status(container, unit)] if unit is not None else None,
    )


def _proxy_logs(container: str) -> dict[tuple[str, str, str], str]:
    return {
        ("devops", "wf-1-1", "gateway-proxy"): "nginx line\n",
        ("devops", "wf-1-1", container): f"{container} progress\n",
    }


@pytest.mark.parametrize("container", ["main", "agent"])
def test_the_log_of_a_workflow_pod_leaves_out_the_running_sidecar(
    kube: FakeCluster, container: str
) -> None:
    """The sidecar `gateway-proxy` runs beside the container of the unit, so the read takes the
    container of the unit and not the nginx log (#10353)."""
    kube.core.answers["list_namespaced_pod"] = [_proxy_pod(container, running(), running())]
    kube.core.answers["read_namespaced_pod_log"] = _proxy_logs(container)

    assert ClusterJobs().log_tail("wf-1", 10, workflow=True) == f"{container} progress\n"


def test_the_end_and_log_of_a_workflow_pod_leave_out_the_ended_sidecar(kube: FakeCluster) -> None:
    """A sidecar that ended with a failure status after the unit does not hide the end of the
    unit (#10353)."""
    kube.core.answers["list_namespaced_pod"] = [
        _proxy_pod("main", terminated(1, "Error"), terminated(137, "Error"))
    ]
    kube.core.answers["read_namespaced_pod_log"] = _proxy_logs("main")

    assert ClusterJobs().log_tail("wf-1", 10, workflow=True) == "main progress\n"
    assert ClusterJobs().pod_end("wf-1", workflow=True) == PodEnd(1, "Error")


def test_a_workflow_pod_with_only_the_sidecar_started_has_no_log_and_no_end(
    kube: FakeCluster,
) -> None:
    """A pod whose sidecar never passed its startup probe has started no container of the unit:
    the nginx log is not the log of the unit (#10353)."""
    kube.core.answers["list_namespaced_pod"] = [
        _proxy_pod("main", waiting("PodInitializing"), running())
    ]
    kube.core.answers["read_namespaced_pod_log"] = _proxy_logs("main")

    tail = ClusterJobs().log_tail("wf-1", 10, workflow=True)

    assert (tail, [c for c in kube.core.calls if c[0] == "read_namespaced_pod_log"]) == ("", [])
    assert ClusterJobs().pod_end("wf-1", workflow=True) == PodEnd()


def _argo_pod(layout: str, main: Any, argo: Any) -> Any:
    """The pod of a Workflow unit with the init container `prepare` and the container `main`, in
    one of the two layouts of Argo. The Argo container comes before `main` in the pod."""
    legacy = layout == "init-and-wait"
    inits, argo_container = (
        (("init", "prepare"), "wait") if legacy else (("prepare",), "supervisor")
    )
    return pod(
        "wf-1-1",
        namespace="devops",
        init_containers=inits,
        containers=(argo_container, "main"),
        init_statuses=[status(name, terminated(0)) for name in inits],
        statuses=[status(argo_container, argo), status("main", main)],
    )


ARGO_POD_LOGS = {
    ("devops", "wf-1-1", name): f"{name} line\n"
    for name in ("init", "wait", "supervisor", "prepare", "main")
}


@pytest.mark.parametrize("layout", ["init-and-wait", "supervisor"])
def test_the_log_of_a_workflow_pod_leaves_out_the_argo_containers(
    kube: FakeCluster, layout: str
) -> None:
    kube.core.answers["list_namespaced_pod"] = [_argo_pod(layout, running(), running())]
    kube.core.answers["read_namespaced_pod_log"] = ARGO_POD_LOGS

    assert ClusterJobs().log_tail("wf-1", 10, workflow=True) == "main line\n"


@pytest.mark.parametrize("layout", ["init-and-wait", "supervisor"])
@pytest.mark.parametrize(
    ("main", "argo", "end"),
    [
        (terminated(75, "Error"), terminated(1, "Error"), PodEnd(75, "Error")),
        (terminated(0, "Completed"), terminated(1, "Error"), PodEnd(0, "Completed")),
        (waiting("PodInitializing"), terminated(1, "Error"), PodEnd(0, "")),
    ],
    ids=["main-failed", "main-succeeded", "main-did-not-start"],
)
def test_the_end_of_a_workflow_pod_leaves_out_the_argo_containers(
    kube: FakeCluster, layout: str, main: Any, argo: Any, end: PodEnd
) -> None:
    """A failed Argo container is not the end of the unit. Before `main` ends, the end is that of
    the init container `prepare` of the template."""
    kube.core.answers["list_namespaced_pod"] = [_argo_pod(layout, main, argo)]

    assert ClusterJobs().pod_end("wf-1", workflow=True) == end


# ── The calls of the command run-job (#8507) ──────────────────────────────────────────────

_READ_BOUND = (5.0, 10.0)


def test_the_jobs_connect_to_the_context_that_the_caller_names() -> None:
    fake = FakeCluster(contexts=("fake", "other"))
    fake.custom_objects.objects[CRONJOBS] = [cronjob_template(RUNNER_TEMPLATE)]

    ClusterJobs(KubernetesService(fake), context="other").cronjob(RUNNER_TEMPLATE)

    assert fake.connects == ["other"]


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda jobs: jobs.cronjob(RUNNER_TEMPLATE), id="cronjob"),
        pytest.param(lambda jobs: jobs.list_jobs({"implement-repo": "aaaa"}), id="list-jobs"),
        pytest.param(
            lambda jobs: jobs.create(["roadmap"], template=RUNNER_TEMPLATE, name="job-y"),
            id="create",
        ),
        pytest.param(lambda jobs: jobs.patch_job("job-x", deadline=60), id="patch"),
        pytest.param(lambda jobs: jobs.delete_job("job-x"), id="delete"),
        pytest.param(lambda jobs: jobs.log_tail("job-x", 10), id="log-tail"),
        pytest.param(lambda jobs: jobs.pod_end("job-x"), id="pod-end"),
        pytest.param(lambda jobs: jobs.newest_pod("job-x"), id="newest-pod"),
        pytest.param(lambda jobs: jobs.template_digest(RUNNER_TEMPLATE), id="template-digest"),
    ],
)
def test_each_call_of_the_jobs_has_a_connect_and_a_read_bound(kube: FakeCluster, call: Any) -> None:
    kube.core.answers["list_namespaced_pod"] = [pod("job-x-1", namespace="devops")]
    kube.custom_objects.objects[JOBS] = [_job("job-x")]

    call(ClusterJobs())

    calls = [*kube.core.calls, *kube.custom_objects.calls]
    assert calls
    assert all(c[1].get("_request_timeout") == _READ_BOUND for c in calls)


def test_the_newest_pod_of_a_job_is_the_pod_that_was_created_last(kube: FakeCluster) -> None:
    kube.core.answers["list_namespaced_pod"] = [
        pod("job-x-old", namespace="devops", creation_timestamp=NOW),
        pod("job-x-new", namespace="devops", creation_timestamp=NOW + timedelta(minutes=5)),
        pod("job-x-mid", namespace="devops", creation_timestamp=NOW + timedelta(minutes=1)),
    ]

    newest = ClusterJobs().newest_pod("job-x")

    (call,) = kube.core.calls
    assert (newest.metadata.name, call[1]["label_selector"], call[1]["namespace"]) == (
        "job-x-new",
        "batch.kubernetes.io/job-name=job-x",
        "devops",
    )


def test_a_job_with_no_pod_has_no_newest_pod(kube: FakeCluster) -> None:
    assert ClusterJobs().newest_pod("job-x") is None


def test_the_follow_reads_the_whole_log_of_the_container_and_yields_its_lines(
    kube: FakeCluster,
) -> None:
    kube.core.answers["read_namespaced_pod_log"] = b"one\ntwo\n"

    lines = list(ClusterJobs().follow_log("job-x-1", "agent", timeout=900.0))

    (call,) = kube.core.calls
    assert (lines, call[1]) == (
        ["one", "two"],
        {
            "name": "job-x-1",
            "namespace": "devops",
            "container": "agent",
            "follow": True,
            "_preload_content": False,
            "_request_timeout": (5.0, 900.0),
        },
    )


def test_a_follow_of_a_log_that_breaks_raises_a_cluster_job_error_with_the_cause(
    kube: FakeCluster,
) -> None:
    kube.core.answers["read_namespaced_pod_log"] = [b"one\n", ProtocolError("Connection broken")]

    with pytest.raises(ClusterJobError, match="Connection broken") as raised:
        list(ClusterJobs().follow_log("job-x-1", None, timeout=900.0))

    assert isinstance(raised.value.__cause__, ProtocolError)


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda jobs: jobs.list_jobs({"implement-repo": "aaaa"}), id="list_jobs"),
        pytest.param(lambda jobs: jobs.cronjob(RUNNER_TEMPLATE), id="cronjob"),
        pytest.param(lambda jobs: jobs.create(["roadmap"], template=RUNNER_TEMPLATE), id="create"),
        pytest.param(lambda jobs: jobs.patch_job("job-x", deadline=60), id="patch_job"),
        pytest.param(lambda jobs: jobs.delete_job("job-x"), id="delete_job"),
    ],
)
def test_a_silent_api_server_raises_a_cluster_job_error_with_the_cause(
    kube: FakeCluster, call: Callable[[ClusterJobs], object]
) -> None:
    """The client has a read bound, so a silent API server raises urllib3's error. A caller of
    `ClusterJobs` catches one type."""
    timeout = ReadTimeoutError(None, "/apis/batch/v1", "Read timed out.")  # type: ignore[arg-type]
    for method in (
        "list_namespaced_custom_object",
        "get_namespaced_custom_object",
        "create_namespaced_custom_object",
        "patch_namespaced_custom_object",
        "delete_namespaced_custom_object",
    ):
        kube.custom_objects.fail(method, timeout)

    with pytest.raises(ClusterJobError, match="Read timed out") as raised:
        call(ClusterJobs())

    assert raised.value.__cause__ is timeout


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda jobs: jobs.log_tail("job-x", 10), id="log_tail"),
        pytest.param(lambda jobs: jobs.pod_end("job-x"), id="pod_end"),
        pytest.param(lambda jobs: jobs.newest_pod("job-x"), id="newest_pod"),
    ],
)
def test_a_silent_api_server_raises_a_cluster_job_error_on_the_pod_reads(
    kube: FakeCluster, call: Callable[[ClusterJobs], object]
) -> None:
    timeout = ReadTimeoutError(None, "/api/v1/pods", "Read timed out.")  # type: ignore[arg-type]
    kube.core.fail("list_namespaced_pod", timeout)

    with pytest.raises(ClusterJobError, match="Read timed out") as raised:
        call(ClusterJobs())

    assert raised.value.__cause__ is timeout


def test_a_refused_follow_is_an_error_that_names_the_action_and_the_status(
    kube: FakeCluster,
) -> None:
    kube.core.fail("read_namespaced_pod_log", api_exception(403, "Forbidden"))

    with pytest.raises(
        ClusterJobError, match="read the log of a Job pod in namespace devops: HTTP 403"
    ):
        ClusterJobs().follow_log("job-x-1", None, timeout=900.0)


def test_a_refusal_shows_the_status_message_of_the_api_server(kube: FakeCluster) -> None:
    """An admission denial or a quota refusal says why in the message of the `Status`."""
    kube.custom_objects.fail(
        "create_namespaced_custom_object",
        api_exception(403, "Forbidden", 'denied by policy "roadmap-service-jobs": no command'),
    )

    with pytest.raises(ClusterJobError) as raised:
        ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)

    assert str(raised.value).endswith(
        'HTTP 403 Forbidden. The API server says: denied by policy "roadmap-service-jobs": no command'
    )


def test_a_refusal_with_no_status_body_has_no_message(kube: FakeCluster) -> None:
    kube.custom_objects.fail("list_namespaced_custom_object", api_exception(500, "Server Error"))

    with pytest.raises(ClusterJobError) as raised:
        ClusterJobs().list_jobs({"implement-repo": "aaaa"})

    assert "The API server says" not in str(raised.value)


# ── The dry run and the refused create (#9493) ────────────────────────────────


def _creates(kube: FakeCluster) -> list[dict[str, Any]]:
    return [
        kwargs
        for method, kwargs in kube.custom_objects.calls
        if method == "create_namespaced_custom_object"
    ]


def test_a_dry_run_create_asks_the_api_for_a_dry_run_and_makes_no_job(kube: FakeCluster) -> None:
    name = ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE, name="probe-x", dry_run=True)

    (call,) = _creates(kube)
    assert (name, call["dry_run"], call["body"]["metadata"]["name"]) == (
        "probe-x",
        "All",
        "probe-x",
    )
    assert kube.custom_objects.objects.get(JOBS, []) == []


def test_a_real_create_asks_for_no_dry_run(kube: FakeCluster) -> None:
    ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE, name="real-x")

    (call,) = _creates(kube)
    assert "dry_run" not in call


@pytest.mark.parametrize("status", [403, 422])
def test_a_create_that_the_api_refuses_with_403_or_422_gives_the_refused_error_with_the_status(
    kube: FakeCluster, status: int
) -> None:
    kube.custom_objects.fail(
        "create_namespaced_custom_object",
        api_exception(status, "Refused", message="A rule says no"),
    )

    with pytest.raises(ClusterJobRefusedError, match="A rule says no") as refused:
        ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE, dry_run=True)

    assert refused.value.status == status


def test_a_create_that_gets_409_or_another_status_is_no_refused_error(kube: FakeCluster) -> None:
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(409, "Conflict"))
    with pytest.raises(ClusterJobExistsError, match="exists"):
        ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE, name="same")

    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(500, "Server"))
    with pytest.raises(ClusterJobError) as failed:
        ClusterJobs().create(["roadmap"], template=RUNNER_TEMPLATE)

    assert not isinstance(failed.value, ClusterJobRefusedError)


# ── Implement Workflow patching, pod status and active pod selection (#3105) ─


def test_patch_workflow_sends_deadline_shutdown_and_annotations_and_skips_empty(
    kube: FakeCluster,
) -> None:
    """`patch_workflow` sends a merge patch to the Argo Workflows resource and skips empty calls."""
    workflows = ("argoproj.io", "v1alpha1", "workflows")
    kube.custom_objects.objects[workflows] = [
        {"metadata": {"name": "wf-1", "namespace": "devops"}, "spec": {}}
    ]
    ClusterJobs().patch_workflow("wf-1")
    assert kube.custom_objects.calls == []

    ClusterJobs().patch_workflow(
        "wf-1",
        deadline=3600,
        shutdown="Terminate",
        annotations={"roadmap.devops-cli/stalled": "true"},
    )
    (call,) = kube.custom_objects.calls
    assert call[0] == "patch_namespaced_custom_object"
    assert call[1]["group"] == "argoproj.io"
    assert call[1]["plural"] == "workflows"
    assert call[1]["name"] == "wf-1"
    assert call[1]["body"] == {
        "spec": {"activeDeadlineSeconds": 3600, "shutdown": "Terminate"},
        "metadata": {"annotations": {"roadmap.devops-cli/stalled": "true"}},
    }


def test_patch_workflow_raises_cluster_job_error_on_api_failure(kube: FakeCluster) -> None:
    kube.custom_objects.fail(
        "patch_namespaced_custom_object", api_exception(403, "Forbidden", "denied")
    )
    with pytest.raises(ClusterJobError, match="patch Workflow in namespace devops: HTTP 403"):
        ClusterJobs().patch_workflow("wf-1", deadline=3600)


def _listed_workflows(kube: FakeCluster, **nodes: dict[str, Any]) -> dict[str, Any]:
    """The Workflows of the API, one for each name with its `status.nodes`, as the listing gives
    them."""
    kube.custom_objects.objects[("argoproj.io", "v1alpha1", "workflows")] = [
        {
            "metadata": {"name": name, "namespace": "devops", "labels": {"a": "1"}},
            "status": {"phase": "Running", "startedAt": NOW.isoformat(), "nodes": held},
        }
        for name, held in nodes.items()
    ]
    return {job.name: job for job in ClusterJobs().list_workflows({"a": "1"})}


def test_list_workflows_sets_has_pod_for_any_pod_node(kube: FakeCluster) -> None:
    """A Pod node in any phase, `Pending` included, marks a Workflow that has started, and
    `pod_started` is the start of its newest Pod node (#10051)."""
    later = NOW + timedelta(seconds=90)

    listed = _listed_workflows(
        kube,
        pending={"n1": {"type": "Pod", "phase": "Pending", "startedAt": NOW.isoformat()}},
        active={
            "n1": {"type": "Pod", "phase": "Succeeded", "startedAt": NOW.isoformat()},
            "n2": {"type": "Pod", "phase": "Running", "startedAt": later.isoformat()},
        },
        queued={},
    )

    assert {name: (job.has_pod, job.pod_started) for name, job in listed.items()} == {
        "pending": (True, NOW),
        "active": (True, later),
        "queued": (False, None),
    }


def _set_nodes(ends: dict[str, str], exit_code: str) -> dict[str, Any]:
    """The nodes of a Workflow whose template is a `containerSet` (#10284): one Pod node with the
    exit code of `main`, and one Container node for each container with its phase."""
    pod_node = {"type": "Pod", "id": "wf-1", "outputs": {"exitCode": exit_code}}
    containers = {
        f"wf-1-{name}": {
            "type": "Container",
            "name": f"wf-1.{name}",
            "boundaryID": "wf-1",
            "phase": phase,
        }
        for name, phase in ends.items()
    }
    return {"wf-1": pod_node, **containers}


@pytest.mark.parametrize(
    ("ends", "code", "expected"),
    [
        ({"agent": "Succeeded", "main": "Failed"}, "75", 75),
        ({"agent": "Succeeded", "main": "Succeeded"}, "0", 0),
        ({"agent": "Failed", "main": "Failed"}, "143", None),
        ({"agent": "Error", "main": "Error"}, "64", None),
    ],
    ids=["main-ran", "succeeded", "disrupted-in-agent", "agent-killed"],
)
def test_a_container_set_main_that_never_ran_its_command_gives_no_exit_code(
    kube: FakeCluster, ends: dict[str, str], code: str, expected: int | None
) -> None:
    """In a `containerSet`, `main` starts with the other containers and waits for them. When one
    of them does not succeed, the exit code of `main` is that of the Argo executor, not of the
    command: the Workflow has no exit code, as for a failed init container, so the Service still
    reads a disruption as an eviction (#10284)."""
    listed = _listed_workflows(kube, wf=_set_nodes(ends, code))

    assert listed["wf"].exit_code == expected


def test_workflow_log_tail_and_pod_end_prefer_running_pod_over_finished_pod(
    kube: FakeCluster,
) -> None:
    """When a multi-pod Workflow has finished and running pods, `log_tail` and `pod_end` read the
    running pod rather than an older finished pod (#3105)."""
    p_prepare = pod("wf-1-prepare", namespace="devops", phase="Succeeded", creation_timestamp=NOW)
    p_agent = pod(
        "wf-1-agent",
        namespace="devops",
        phase="Running",
        containers=("main",),
        creation_timestamp=NOW - timedelta(seconds=5),
        statuses=[status("main", running())],
    )
    kube.core.answers["list_namespaced_pod"] = [p_prepare, p_agent]
    kube.core.answers["read_namespaced_pod_log"] = b"agent progress\n"

    tail = ClusterJobs().log_tail("wf-1", 10, workflow=True)
    end = ClusterJobs().pod_end("wf-1", workflow=True)
    assert tail == "agent progress\n"
    assert end == PodEnd()
