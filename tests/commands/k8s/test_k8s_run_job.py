"""`devops k8s run-job`: a Job from CronJob devops-cli's template, followed to its exit code."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import typer
from click.testing import CliRunner
from urllib3.exceptions import ProtocolError, ReadTimeoutError

from devops_cli.commands.k8s.cluster_jobs import _stream_logs, run_job
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE, build_job, job_name
from devops_cli.k8s.cluster_job_api import ClusterJobs
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.cluster_jobs import (
    CRONJOB,
    WAITING,
    JobCluster,
    job_pod,
    listed_job,
    phase_runner_cronjob_manifest,
    runner_cronjob_manifest,
)
from tests.support.fakes.kubernetes import (
    FAKE_CONTEXT,
    NOW,
    api_exception,
    connection_refused,
)
from tests.support.fakes.process import ProcessFake

REPO = "example/roadmap"
PHASES = ("prepare", "agent", "publish")
REPO_ENV = "DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY"
LOCK_LABEL = "implement-repo"

_app = typer.Typer()
_app.command()(run_job)
RUN_JOB = typer.main.get_command(_app)


def _label(repo: str) -> str:
    """The value of the label `implement-repo` for `repo`, as the Service computes it."""
    from devops_cli.k8s.cluster_job import repository_label

    return repository_label(repo)


def _run(*args: str) -> Any:
    return CliRunner().invoke(RUN_JOB, ["--context", FAKE_CONTEXT, *args])


def _without(job: dict[str, Any]) -> dict[str, Any]:
    """The Job with args, name and the job label taken back out."""
    stripped = copy.deepcopy(job)
    for metadata in (stripped["metadata"], stripped["spec"]["template"]["metadata"]):
        metadata.get("labels", {}).pop("app.kubernetes.io/name", None)
    stripped["metadata"].pop("name")
    stripped["metadata"].pop("namespace")
    stripped["spec"]["template"]["spec"]["containers"][0].pop("args")
    return stripped


def test_the_job_equals_the_template_but_for_args_name_and_label() -> None:
    job = build_job(CRONJOB, ["ai", "gateway", "status"], "devops-cli-20261004-020000-abcd")
    template = copy.deepcopy(CRONJOB["spec"]["jobTemplate"])
    template["spec"]["template"]["metadata"]["labels"].pop("app.kubernetes.io/name")
    template["spec"]["template"]["spec"]["containers"][0].pop("args")
    assert (
        _without(job)["spec"],
        job["metadata"]["name"],
        job["metadata"]["labels"]["app.kubernetes.io/name"],
        job["spec"]["template"]["metadata"]["labels"]["app.kubernetes.io/name"],
        job["spec"]["template"]["spec"]["containers"][0]["args"],
    ) == (
        template["spec"],
        "devops-cli-20261004-020000-abcd",
        "devops-cli-job",
        "devops-cli-job",
        ["ai", "gateway", "status"],
    )


def test_two_run_jobs_carry_distinct_instance_ids(cluster_jobs: JobCluster) -> None:
    """Two Jobs started by `devops k8s run-job` each set `OTEL_RESOURCE_ATTRIBUTES` to
    `service.instance.id=<job-name>`, so concurrent Jobs keep separate metric streams (#8463)."""
    first = _run("--", "--version")
    second = _run("--", "--version")

    assert (first.exit_code, second.exit_code, len(cluster_jobs.created)) == (0, 0, 2)
    entries = [
        next(
            entry
            for entry in job["spec"]["template"]["spec"]["containers"][0]["env"]
            if entry["name"] == "OTEL_RESOURCE_ATTRIBUTES"
        )
        for job in cluster_jobs.created
    ]
    assert [("valueFrom" in entry, entry.get("value")) for entry in entries] == [
        (False, f"service.instance.id={job['metadata']['name']}") for job in cluster_jobs.created
    ]
    assert entries[0]["value"] != entries[1]["value"]


def test_a_template_without_the_devops_cli_container_is_refused() -> None:
    broken = copy.deepcopy(CRONJOB)
    broken["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]["name"] = "other"
    with pytest.raises(ClusterJobError) as raised:
        build_job(broken, ["--version"], "devops-cli-x")
    assert raised.value.error_code == "K8S_CLUSTER_JOB_ERROR"


def test_job_names_carry_utc_time_and_four_hex() -> None:
    name = job_name(datetime(2026, 10, 4, 2, 14, 5, tzinfo=UTC))
    assert (name[:27], len(name), int(name[-4:], 16) >= 0) == (
        "devops-cli-20261004-021405-",
        31,
        True,
    )


def test_the_command_exits_with_the_containers_exit_code(
    cluster_jobs: JobCluster, process_fake: ProcessFake
) -> None:
    cluster_jobs.pods(job_pod("job-pod", containers={"devops-cli": 3}))
    cluster_jobs.logs(b"first line\nsecond line\n")
    result = _run("--", "no-such-command", "--dry-run")
    created = cluster_jobs.created[0]
    (read,) = cluster_jobs.log_reads()
    assert (
        result.exit_code,
        created["spec"]["template"]["spec"]["containers"][0]["args"],
        (read["name"], read["namespace"], read["container"], read["follow"]),
        "first line\nsecond line" in result.output,
        process_fake.calls,
    ) == (3, ["no-such-command", "--dry-run"], ("job-pod", "devops", "devops-cli", True), True, [])


def test_the_follow_streams_the_whole_log_and_is_bound_by_the_deadline_of_the_cronjob(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--", "--version")
    (read,) = cluster_jobs.log_reads()
    assert (
        result.exit_code,
        read["_preload_content"],
        "tail_lines" in read,
        read["_request_timeout"],
    ) == (0, False, False, (5.0, 7200.0 + 300.0))


def test_the_follow_of_a_stage_job_is_bound_by_its_longer_deadline(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--template", "stage", "--repo", REPO, "--item", "7", "--", *STAGE_ARGS)
    reads = cluster_jobs.log_reads()
    assert (result.exit_code, {read["_request_timeout"] for read in reads}) == (
        0,
        {(5.0, 10800.0 + 300.0)},
    )


def test_the_follow_masks_a_secret_in_a_log_line(cluster_jobs: JobCluster) -> None:
    secret = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
    cluster_jobs.logs(f"token {secret}\n".encode())

    result = _run("--", "--version")

    assert (result.exit_code, secret in result.output, "token" in result.output) == (0, False, True)


def test_no_wait_creates_the_job_and_prints_its_name(cluster_jobs: JobCluster) -> None:
    result = _run("--no-wait", "--", "--version")
    name = cluster_jobs.created[0]["metadata"]["name"]
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        name in output,
        f"kubectl -n devops logs -f job/{name}" in output,
    ) == (
        0,
        True,
        True,
    )
    assert cluster_jobs.calls == ["get_namespaced_custom_object", "create_namespaced_custom_object"]


def test_the_job_is_created_from_the_cronjob_that_the_command_read_once(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--no-wait", "--", "--version")
    cronjob_reads = [
        call[1]["name"]
        for call in cluster_jobs.cluster.custom_objects.calls
        if call[0] == "get_namespaced_custom_object"
    ]
    assert (result.exit_code, cronjob_reads) == (0, ["devops-cli"])


def test_dry_run_makes_no_request_and_prints_the_requests_in_order(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--dry-run", "--", "ai", "gateway", "status")
    output = " ".join(result.output.split())
    order = [
        "GET cronjob devops/devops-cli (context fake)",
        "POST job devops/<devops-cli-yyyymmdd-hhmmss-xxxx> (context fake)",
        '"args": [',
        "GET pods of job <devops-cli-yyyymmdd-hhmmss-xxxx> (context fake)",
        "GET log of container devops-cli of the newest pod of job "
        "<devops-cli-yyyymmdd-hhmmss-xxxx> (context fake)",
    ]
    positions = [output.find(text) for text in order]
    assert (
        result.exit_code,
        result.exception,
        -1 in positions,
        positions == sorted(positions),
        "no request was made" in output,
        "kubectl" in output,
        cluster_jobs.calls,
    ) == (0, None, False, True, True, False, []), output


def test_dry_run_with_no_wait_lists_only_the_read_and_the_create() -> None:
    from devops_cli.commands.k8s.cluster_jobs import JobRun, dry_run_job

    result = dry_run_job(["--version"], FAKE_CONTEXT, wait=False, start_timeout=5.0)
    assert (
        type(result),
        result.dry_run,
        result.exit_code,
        [r.method for r in result.requests],
    ) == (JobRun, True, None, ["GET", "POST"])


_CALL_OF = {
    "cronjob": "get_namespaced_custom_object",
    "jobs": "list_namespaced_custom_object",
    "job": "create_namespaced_custom_object",
    "pods": "list_namespaced_pod",
    "log": "read_namespaced_pod_log",
}


def test_the_dry_run_lists_exactly_the_requests_a_run_then_makes(
    cluster_jobs: JobCluster,
) -> None:
    """A run whose pod starts at once and reports its exit code at once makes each listed
    request once, in order."""
    from devops_cli.commands.k8s.cluster_jobs import dry_run_job

    planned = dry_run_job(["--version"], FAKE_CONTEXT, wait=True, start_timeout=5.0).requests
    result = _run("--", "--version")
    assert (result.exit_code, cluster_jobs.calls) == (
        0,
        [_CALL_OF[request.target.split()[0]] for request in planned],
    )


def test_a_missing_cronjob_exits_1_with_the_deploy_stack_hint(cluster_jobs: JobCluster) -> None:
    cluster_jobs.set_cronjob("devops-cli", None)
    result = _run("--", "--version")
    assert (
        result.exit_code,
        "devops k8s deploy-stack --stack devops" in result.output,
        cluster_jobs.created,
    ) == (
        1,
        True,
        [],
    )


def test_a_pod_that_never_starts_exits_1_naming_describe(cluster_jobs: JobCluster) -> None:
    cluster_jobs.pods(job_pod(containers={"devops-cli": WAITING}))
    result = _run("--start-timeout", "0", "--", "--version")
    name = cluster_jobs.created[0]["metadata"]["name"]
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"kubectl -n devops describe job/{name}" in output,
        "Container devops-cli of Job" in output,
        cluster_jobs.log_reads(),
    ) == (1, True, True, [])


def test_a_pod_that_is_running_but_whose_container_waits_has_not_started(
    cluster_jobs: JobCluster, clock: ClockFake
) -> None:
    """The start wait follows the container, not the phase of the pod: the pod is Running while an
    init container runs."""
    cluster_jobs.pods(job_pod(containers={"devops-cli": WAITING}, init={"prepare": None}))

    result = _run("--start-timeout", "6", "--", "--version")

    assert (result.exit_code, clock.waits) == (1, [2.0, 2.0, 2.0])


def test_the_wait_ends_when_the_container_starts(
    cluster_jobs: JobCluster, clock: ClockFake
) -> None:
    cluster_jobs.pods(job_pod(containers={"devops-cli": WAITING}))
    clock.after_each_sleep(lambda: cluster_jobs.pods(job_pod(containers={"devops-cli": 0})))

    result = _run("--", "--version")

    assert (result.exit_code, clock.waits, len(cluster_jobs.log_reads())) == (0, [2.0], 1)


def test_the_exit_code_is_read_again_until_the_status_lands(
    cluster_jobs: JobCluster, clock: ClockFake
) -> None:
    cluster_jobs.pods(job_pod(containers={"devops-cli": None}))
    clock.after_each_sleep(lambda: cluster_jobs.pods(job_pod(containers={"devops-cli": 4})))

    result = _run("--", "--version")

    assert (result.exit_code, clock.waits) == (4, [2.0])


def test_a_status_that_never_lands_exits_1_after_ten_reads(
    cluster_jobs: JobCluster, clock: ClockFake
) -> None:
    cluster_jobs.pods(job_pod(containers={"devops-cli": None}))

    result = _run("--", "--version")

    assert (result.exit_code, "reported no exit code" in " ".join(result.output.split())) == (
        1,
        True,
    )
    assert clock.waits == [2.0] * 9


@pytest.mark.parametrize("newest_first", [True, False])
def test_the_follow_and_the_exit_code_read_the_newest_pod_of_the_job(
    cluster_jobs: JobCluster, newest_first: bool
) -> None:
    """A stage Job runs a pod again after exit 75, so one Job can have more than one pod."""
    old = job_pod("job-pod-old", containers={"devops-cli": 75}, created=NOW)
    new = job_pod("job-pod-new", containers={"devops-cli": 0}, created=NOW + timedelta(minutes=5))
    cluster_jobs.pods(*((new, old) if newest_first else (old, new)))

    result = _run("--", "--version")

    assert (result.exit_code, [read["name"] for read in cluster_jobs.log_reads()]) == (
        0,
        ["job-pod-new"],
    )


def test_the_exit_code_is_the_one_of_the_pod_that_was_streamed(
    cluster_jobs: JobCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Job controller may make a replacement pod after the stream ended (a disruption, with
    no backoff). The code of the container is the code of the pod that run-job streamed."""
    old = job_pod("job-pod-old", containers={"devops-cli": 75}, created=NOW)
    new = job_pod(
        "job-pod-new", containers={"devops-cli": None}, created=NOW + timedelta(minutes=5)
    )
    cluster_jobs.pods(old)
    read = cluster_jobs.cluster.core.read_namespaced_pod_log

    def read_then_replace(*args: Any, **kwargs: Any) -> Any:
        response = read(*args, **kwargs)
        cluster_jobs.pods(old, new)
        return response

    monkeypatch.setattr(cluster_jobs.cluster.core, "read_namespaced_pod_log", read_then_replace)

    result = _run("--", "--version")

    assert (result.exit_code, [read["name"] for read in cluster_jobs.log_reads()]) == (
        75,
        ["job-pod-old"],
    )


def test_a_refusal_of_the_api_server_during_the_follow_names_the_job(
    cluster_jobs: JobCluster,
) -> None:
    cluster_jobs.cluster.core.fail("list_namespaced_pod", api_exception(500, "Server Error"))

    result = _run("--", "--version")

    name = cluster_jobs.created[0]["metadata"]["name"]
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"Following Job {name} stopped" in output,
        f"kubectl -n devops describe job/{name}" in output,
        "HTTP 500" in output,
    ) == (1, True, True, True)


def test_a_write_error_while_the_log_streams_closes_the_response(
    cluster_jobs: JobCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A closed pipe raises from the write of a line. The response closes at once, while the
    error still holds the frame of the loop, and not when the garbage collector finds it."""
    cluster_jobs.logs([b"one\n", b"two\n"])
    closed: list[str] = []
    read = cluster_jobs.cluster.core.read_namespaced_pod_log

    def read_and_watch(*args: Any, **kwargs: Any) -> Any:
        response = read(*args, **kwargs)
        response.close = lambda: closed.append("closed")
        return response

    def broken_pipe(text: str) -> None:
        raise BrokenPipeError(text)

    monkeypatch.setattr(cluster_jobs.cluster.core, "read_namespaced_pod_log", read_and_watch)
    monkeypatch.setattr("devops_cli.commands.k8s.cluster_jobs.write_stdout", broken_pipe)

    with pytest.raises(BrokenPipeError) as raised:
        _stream_logs(ClusterJobs(), "job-pod", "devops-cli", 60.0)

    assert (raised.value.__traceback__ is not None, closed) == (True, ["closed"])


def test_a_stream_that_breaks_ends_run_job_with_exit_1_and_names_the_job(
    cluster_jobs: JobCluster,
) -> None:
    cluster_jobs.logs([b"partial line\n", ProtocolError("Connection broken: IncompleteRead")])

    result = _run("--", "--version")

    name = cluster_jobs.created[0]["metadata"]["name"]
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"Following Job {name} stopped" in output,
        "partial line" in output,
    ) == (
        1,
        True,
        True,
    )


def test_a_read_that_times_out_ends_run_job_with_exit_1_and_names_the_job(
    cluster_jobs: JobCluster,
) -> None:
    cluster_jobs.cluster.core.fail(
        "list_namespaced_pod",
        ReadTimeoutError(None, "/api/v1/pods", "Read timed out."),  # type: ignore[arg-type]
    )

    result = _run("--", "--version")

    name = cluster_jobs.created[0]["metadata"]["name"]
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"Following Job {name} stopped" in output,
        "Read timed out" in output,
    ) == (
        1,
        True,
        True,
    )


def test_an_api_server_that_does_not_answer_ends_run_job_before_any_job(
    cluster_jobs: JobCluster,
) -> None:
    cluster_jobs.cluster.custom_objects.fail(
        "get_namespaced_custom_object", connection_refused("/apis/batch/v1")
    )

    result = _run("--", "--version")

    assert (
        result.exit_code,
        "A call to the Kubernetes API failed" in " ".join(result.output.split()),
        cluster_jobs.created,
    ) == (1, True, [])


def test_a_context_that_the_kubeconfig_does_not_name_ends_run_job_with_a_message(
    cluster_jobs: JobCluster,
) -> None:
    result = CliRunner().invoke(RUN_JOB, ["--context", "no-such-context", "--", "--version"])

    assert (
        result.exit_code,
        "A call to the Kubernetes API failed" in " ".join(result.output.split()),
        cluster_jobs.created,
    ) == (1, True, [])


def test_a_refusal_of_the_api_server_shows_its_status_message(cluster_jobs: JobCluster) -> None:
    cluster_jobs.cluster.custom_objects.fail(
        "create_namespaced_custom_object",
        api_exception(403, "Forbidden", 'denied by policy "roadmap-service-jobs"'),
    )

    result = _run("--", "--version")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "HTTP 403 Forbidden" in output,
        'denied by policy "roadmap-service-jobs"' in output,
    ) == (1, True, True)


def test_a_command_that_reaches_the_cluster_starts_no_kubectl(
    cluster_jobs: JobCluster, process_fake: ProcessFake
) -> None:
    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    assert (result.exit_code, process_fake.calls) == (0, [])


def test_a_runner_job_changes_only_the_args_of_the_runner_container_and_adds_env_and_labels() -> (
    None
):
    cronjob = runner_cronjob_manifest()
    name = job_name(datetime(2026, 10, 4, 2, 14, 5, tzinfo=UTC), RUNNER_TEMPLATE)
    job = build_job(
        cronjob,
        ["roadmap", "implement", "--item", "7", "--confirm"],
        name,
        template=RUNNER_TEMPLATE,
        env={"DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY": "example/project"},
        labels={"implement-repo": "0123456789abcdef"},
    )
    pod = job["spec"]["template"]
    (container,) = pod["spec"]["containers"]
    template = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    assert (
        name.startswith("devops-cli-runner-20261004-021405-"),
        container["args"],
        container["env"],
        {key: value for key, value in container.items() if key not in {"args", "env"}},
        job["metadata"]["labels"],
        pod["metadata"]["labels"]["implement-repo"],
    ) == (
        True,
        ["roadmap", "implement", "--item", "7", "--confirm"],
        [
            *template["env"],
            {"name": "DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY", "value": "example/project"},
        ],
        {key: value for key, value in template.items() if key not in {"args", "env"}},
        {
            "app.kubernetes.io/name": "devops-cli-job",
            "app.kubernetes.io/component": "roadmap-implement",
            "app.kubernetes.io/part-of": "devops-cli-stack",
            "app.kubernetes.io/managed-by": "devops-cli",
            "implement-repo": "0123456789abcdef",
        },
        "0123456789abcdef",
    )


def test_an_env_name_that_the_template_sets_is_replaced_not_repeated() -> None:
    job = build_job(
        runner_cronjob_manifest(),
        ["--version"],
        "devops-cli-runner-x",
        template=RUNNER_TEMPLATE,
        env={"DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER": "false"},
    )
    (container,) = job["spec"]["template"]["spec"]["containers"]
    assert container["env"] == [
        {"name": "DEVOPS_CLI_ROADMAP_IMPLEMENT_IN_RUNNER", "value": "false"}
    ]


def test_the_runner_template_reads_its_own_cronjob_and_follows_its_container(
    cluster_jobs: JobCluster,
) -> None:
    result = _run(
        "--template", "runner", "--repo", REPO, "--", "roadmap", "implement", "--item", "7"
    )
    name = cluster_jobs.created[0]["metadata"]["name"]
    (container,) = cluster_jobs.created[0]["spec"]["template"]["spec"]["containers"]
    (read,) = cluster_jobs.log_reads()
    assert (
        result.exit_code,
        cluster_jobs.cluster.custom_objects.calls[0][1]["name"],
        name.startswith("devops-cli-implement-"),
        container["name"],
        container["args"],
        read["container"],
    ) == (0, "devops-cli-runner", True, "runner", ["roadmap", "implement", "--item", "7"], "runner")


def test_the_runner_template_on_the_phases_follows_each_container_in_turn(
    cluster_jobs: JobCluster,
) -> None:
    """Each container runs its phase, and run-job follows `prepare`, `agent` and `publish` in
    turn and reads the exit code of each by its name (#3700, #6690)."""
    cluster_jobs.set_cronjob("devops-cli-runner", phase_runner_cronjob_manifest())
    result = _run(
        "--template", "runner", "--repo", REPO, "--", "roadmap", "implement", "--item", "7"
    )
    followed = [read["container"] for read in cluster_jobs.log_reads()]
    assert (result.exit_code, followed) == (0, ["prepare", "agent", "publish"])


def test_a_phase_that_fails_ends_the_follow_with_its_exit_code(cluster_jobs: JobCluster) -> None:
    """`publish` does not start after `agent` failed, so run-job follows no more containers."""
    cluster_jobs.set_cronjob("devops-cli-runner", phase_runner_cronjob_manifest())
    cluster_jobs.pods(job_pod(containers={"publish": WAITING}, init={"prepare": 0, "agent": 137}))
    result = _run(
        "--template", "runner", "--repo", REPO, "--", "roadmap", "implement", "--item", "7"
    )
    followed = [read["container"] for read in cluster_jobs.log_reads()]
    assert (result.exit_code, followed) == (137, ["prepare", "agent"])


def test_a_missing_runner_cronjob_names_it(cluster_jobs: JobCluster) -> None:
    cluster_jobs.set_cronjob("devops-cli-runner", None)
    result = _run("--template", "runner", "--repo", REPO, "--", "--version")
    assert (result.exit_code, "CronJob devops/devops-cli-runner not found" in result.output) == (
        1,
        True,
    )


def test_the_dry_run_of_the_runner_template_names_its_cronjob() -> None:
    result = _run("--template", "runner", "--repo", REPO, "--dry-run", "--", "roadmap", "implement")
    assert (
        result.exit_code,
        "GET cronjob devops/devops-cli-runner" in result.output,
        "<devops-cli-implement-name-xxxxxx>" in result.output,
        "GET cronjob devops/devops-cli " in result.output,
    ) == (0, True, True, False), result.output


def test_the_dry_run_of_the_runner_template_lists_the_reads_of_each_phase_container() -> None:
    """A dry run reads no CronJob, so it lists the reads of each container of the runner template
    in git, which holds the containers of the phases (#3700, #6690, #6691)."""
    result = _run("--template", "runner", "--repo", REPO, "--dry-run", "--", "roadmap", "implement")
    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        [f"log of container {phase}" in output for phase in ("prepare", "agent", "publish")],
        "one container" in output,
    ) == (0, [True, True, True], False), result.output


def test_the_dry_run_of_the_runner_template_shows_the_create_of_the_three_containers() -> None:
    """The runner template in git holds the init containers prepare and agent and the container
    publish (#3700). The dry run shows the create of that Job alone, each container with its
    phase, and no Job of one container `runner` (#6743, #6691)."""
    from devops_cli.commands.k8s.cluster_jobs import dry_run_job

    args = ["roadmap", "implement", "--item", "7"]
    planned = dry_run_job(args, None, wait=False, start_timeout=5.0, template=RUNNER_TEMPLATE)
    shown = {}
    for request in planned.requests:
        if request.stdin:
            pod = json.loads(request.stdin)["spec"]["template"]["spec"]
            containers = [*pod.get("initContainers", []), *pod["containers"]]
            shown[request.condition] = {c["name"]: c["args"] for c in containers}

    assert shown == {
        "CronJob devops/devops-cli-runner exists": {
            phase: [*args, "--phase", phase, "--work", "/run/roadmap"] for phase in PHASES
        },
    }


def test_the_dry_run_of_another_template_shows_its_one_container() -> None:
    from devops_cli.commands.k8s.cluster_jobs import dry_run_job

    planned = dry_run_job(["--version"], None, wait=False, start_timeout=5.0)
    (create,) = (r for r in planned.requests if r.stdin)
    pod = json.loads(create.stdin)["spec"]["template"]["spec"]

    assert ([c["name"] for c in pod["containers"]], "initContainers" in pod) == (
        ["devops-cli"],
        False,
    )


def test_an_unknown_template_is_refused() -> None:
    result = _run("--template", "other", "--", "--version")
    assert (result.exit_code, "runner" in result.output) == (2, True)


def test_the_runner_template_scopes_the_token_of_the_job_to_the_repository(
    cluster_jobs: JobCluster,
) -> None:
    """A runner Job refuses to run unless its token names the one repository (#2667), so
    `--repo` sets the variable that the Service sets on the Jobs it creates."""
    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    (container,) = cluster_jobs.created[0]["spec"]["template"]["spec"]["containers"]
    assert (result.exit_code, {e["name"]: e["value"] for e in container["env"]}[REPO_ENV]) == (
        0,
        REPO,
    )


def test_the_runner_template_without_a_repository_is_refused_before_any_request(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--template", "runner", "--", "roadmap", "implement")

    assert (
        result.exit_code,
        "--repo" in result.output,
        cluster_jobs.calls,
        cluster_jobs.created,
    ) == (
        1,
        True,
        [],
        [],
    )


def test_the_dry_run_of_the_runner_template_without_a_repository_is_refused() -> None:
    result = _run("--template", "runner", "--dry-run", "--", "roadmap", "implement")

    assert (result.exit_code, "--repo" in result.output) == (1, True)


def test_the_dry_run_of_the_runner_template_shows_the_token_repository() -> None:
    result = _run("--template", "runner", "--repo", REPO, "--dry-run", "--", "roadmap", "implement")

    assert (result.exit_code, REPO_ENV in result.output, REPO in result.output) == (0, True, True)


def test_a_repository_with_the_default_template_is_refused(cluster_jobs: JobCluster) -> None:
    result = _run("--repo", REPO, "--", "--version")

    assert (result.exit_code, "--template runner" in result.output, cluster_jobs.created) == (
        1,
        True,
        [],
    )


def test_a_repository_that_is_not_owner_slash_name_is_refused(cluster_jobs: JobCluster) -> None:
    result = _run("--template", "runner", "--repo", "no-slash", "--", "--version")

    assert (result.exit_code, cluster_jobs.created) == (2, [])


# ── The label and the lock of a runner Job (#2913) ────────────────────────────────────────


def test_the_repository_label_is_a_digest_that_fits_a_label_value() -> None:
    label = _label(REPO)

    assert (len(label), label == _label(REPO), label == _label("a/b")) == (
        16,
        True,
        False,
    )
    assert int(label, 16) >= 0


def test_the_repository_label_is_the_same_for_every_spelling_of_the_name() -> None:
    """GitHub names are not case sensitive, so one repository has one label."""
    assert _label("Example/Roadmap") == _label(REPO)


def test_a_running_job_blocks_a_runner_job_of_another_spelling_of_the_repository(
    cluster_jobs: JobCluster,
) -> None:
    cluster_jobs.listed = [listed_job("devops-cli-runner-20261031-010101-abcd", REPO)]

    result = _run("--template", "runner", "--repo", "Example/Roadmap", "--", "roadmap", "implement")

    assert (result.exit_code, cluster_jobs.created) == (1, [])


def test_a_running_job_of_another_repository_does_not_block_a_runner_job(
    cluster_jobs: JobCluster,
) -> None:
    cluster_jobs.listed = [listed_job("devops-cli-runner-20261031-010101-abcd", "example/other")]

    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    assert (result.exit_code, len(cluster_jobs.created)) == (0, 1)


def test_a_runner_job_and_its_pod_carry_the_label_of_the_repository(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    (job,) = cluster_jobs.created
    pod = job["spec"]["template"]["metadata"]["labels"]
    assert (
        result.exit_code,
        job["metadata"]["labels"][LOCK_LABEL],
        pod[LOCK_LABEL],
    ) == (0, _label(REPO), _label(REPO))


def test_a_job_of_the_default_template_carries_no_repository_label(
    cluster_jobs: JobCluster,
) -> None:
    result = _run("--", "--version")

    (job,) = cluster_jobs.created
    assert (result.exit_code, LOCK_LABEL in job["metadata"]["labels"]) == (0, False)
    assert "list_namespaced_custom_object" not in cluster_jobs.calls


def test_extra_labels_go_on_the_job_and_on_its_pod(cluster_jobs: JobCluster) -> None:
    """A caller that names extra labels gives them to the Job and to its pod, beside the job label,
    and the running-Job guard still looks for the labels of a repository alone (#8122)."""
    from devops_cli.commands.k8s.cluster_jobs import execute_job

    execute_job(
        ["--version"],
        FAKE_CONTEXT,
        wait=False,
        start_timeout=5.0,
        labels={"browser-client": "true"},
    )

    (job,) = cluster_jobs.created
    assert (
        job["metadata"]["labels"]["browser-client"],
        job["spec"]["template"]["metadata"]["labels"]["browser-client"],
        job["metadata"]["labels"]["app.kubernetes.io/name"],
        "list_namespaced_custom_object" in cluster_jobs.calls,
    ) == ("true", "true", "devops-cli-job", False)


def test_the_dry_run_shows_the_extra_labels_and_looks_for_no_job() -> None:
    from devops_cli.commands.k8s.cluster_jobs import dry_run_job

    planned = dry_run_job(
        ["--version"],
        FAKE_CONTEXT,
        wait=False,
        start_timeout=5.0,
        labels={"browser-client": "true"},
    )
    create = next(request for request in planned.requests if request.method == "POST")
    job = json.loads(create.stdin or "{}")
    assert (
        [request.method for request in planned.requests],
        job["metadata"]["labels"]["browser-client"],
        job["spec"]["template"]["metadata"]["labels"]["browser-client"],
    ) == (["GET", "POST"], "true", "true")


def test_a_runner_job_looks_for_the_jobs_of_the_repository_by_their_label(
    cluster_jobs: JobCluster,
) -> None:
    _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    lookups = [
        (call[1]["label_selector"], call[1]["namespace"], call[1]["plural"])
        for call in cluster_jobs.cluster.custom_objects.calls
        if call[0] == "list_namespaced_custom_object"
    ]
    assert lookups == [(f"{LOCK_LABEL}={_label(REPO)}", "devops", "jobs")]


def test_a_running_job_of_the_repository_blocks_a_runner_job(cluster_jobs: JobCluster) -> None:
    cluster_jobs.listed = [listed_job("devops-cli-runner-20261031-010101-abcd", REPO)]

    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "devops-cli-runner-20261031-010101-abcd" in output,
        REPO in output,
        cluster_jobs.created,
    ) == (1, True, True, [])


@pytest.mark.parametrize("condition", ["Complete", "Failed"])
def test_a_job_that_ended_does_not_block_a_runner_job(
    cluster_jobs: JobCluster, condition: str
) -> None:
    cluster_jobs.listed = [listed_job("devops-cli-runner-20261031-010101-abcd", REPO, condition)]

    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    assert (result.exit_code, len(cluster_jobs.created)) == (0, 1)


def test_a_running_job_blocks_a_runner_job_after_one_that_ended(cluster_jobs: JobCluster) -> None:
    cluster_jobs.listed = [
        listed_job("devops-cli-runner-old", REPO, "Complete"),
        listed_job("devops-cli-runner-new", REPO),
    ]

    result = _run("--template", "runner", "--repo", REPO, "--", "roadmap", "implement")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        "devops-cli-runner-new" in output,
        "devops-cli-runner-old" in output,
    ) == (
        1,
        True,
        False,
    )


def test_the_dry_run_of_the_runner_template_lists_the_lookup_and_the_label() -> None:
    result = _run("--template", "runner", "--repo", REPO, "--dry-run", "--", "roadmap", "implement")

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        f"GET jobs in devops with the labels {LOCK_LABEL}={_label(REPO)}" in output,
        f'"{LOCK_LABEL}": "{_label(REPO)}"' in result.output,
    ) == (0, True, True), result.output


def test_the_dry_run_lists_exactly_the_requests_of_a_run_on_the_phases(
    cluster_jobs: JobCluster,
) -> None:
    """For a CronJob on the phases, a run makes each request of the dry run: the shared requests
    and the reads of each container (#3700, #6690, #6691)."""
    from devops_cli.commands.k8s.cluster_jobs import dry_run_job

    cluster_jobs.set_cronjob("devops-cli-runner", phase_runner_cronjob_manifest())
    args = ["roadmap", "implement"]
    planned = dry_run_job(
        args,
        FAKE_CONTEXT,
        wait=True,
        start_timeout=5.0,
        template=RUNNER_TEMPLATE,
        env={REPO_ENV: REPO},
        repo=REPO,
    ).requests
    result = _run("--template", "runner", "--repo", REPO, "--", *args)
    assert (result.exit_code, cluster_jobs.calls) == (
        0,
        [_CALL_OF[request.target.split()[0]] for request in planned],
    )


def test_the_dry_run_of_the_runner_template_shows_job_name_placeholder_and_repo_labels() -> None:
    result = _run(
        "--template", "runner", "--repo", "dan-petty/devops-cli", "--dry-run", "--", "true"
    )
    assert result.exit_code == 0
    assert "<devops-cli-implement-name-xxxxxx>" in result.output
    assert '"roadmap.devops-cli/owner": "dan-petty"' in result.output
    assert '"roadmap.devops-cli/repo": "devops-cli"' in result.output
    assert '"roadmap.devops-cli/repository": "dan-petty/devops-cli"' in result.output
    assert '"app.kubernetes.io/component": "roadmap-implement"' in result.output


# ── The stage template (#5483) ────────────────────────────────────────────────

STAGE_ARGS = ("roadmap", "stage", "--repo", REPO, "--job-item", "7", "--confirm")


def test_a_stage_job_carries_the_labels_of_its_item_and_names_itself_and_its_deadline(
    cluster_jobs: JobCluster,
) -> None:
    before = datetime.now(UTC)

    result = _run("--template", "stage", "--repo", REPO, "--item", "7", "--", *STAGE_ARGS)

    (job,) = cluster_jobs.created
    pod = job["spec"]["template"]["spec"]
    containers = [*pod["initContainers"], *pod["containers"]]
    container = containers[-1]
    env = {entry["name"]: entry.get("value") for entry in container["env"]}
    deadline = datetime.fromisoformat(env["DEVOPS_CLI_ROADMAP_STAGE_JOB_DEADLINE"])
    labels = job["spec"]["template"]["metadata"]["labels"]
    assert result.exit_code == 0, result.output
    assert (
        job["metadata"]["name"].startswith("devops-cli-stage-roadmap-7-"),
        [c["name"] for c in containers],
        [c["args"] for c in containers],
        env["DEVOPS_CLI_ROADMAP_STAGE_JOB"],
        env[REPO_ENV],
        deadline >= before + timedelta(seconds=10800),
        labels["roadmap.devops-cli/item"],
        labels["app.kubernetes.io/component"],
    ) == (
        True,
        ["prepare", "agent", "publish"],
        [[*STAGE_ARGS, "--phase", name, "--work", "/run/roadmap"] for name in PHASES],
        job["metadata"]["name"],
        REPO,
        True,
        "7",
        "roadmap-stage",
    )


def test_a_running_stage_job_of_the_item_blocks_a_second_one(cluster_jobs: JobCluster) -> None:
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.k8s.cluster_job import stage_job_labels

    cluster_jobs.listed = [
        {
            "metadata": {
                "name": "devops-cli-stage-a",
                "namespace": "devops",
                "labels": stage_job_labels(RepoRef(REPO), 7),
            }
        }
    ]

    result = _run("--template", "stage", "--repo", REPO, "--item", "7", "--", *STAGE_ARGS)

    assert (result.exit_code, cluster_jobs.created) == (1, [])
    assert "devops-cli-stage-a" in result.output


@pytest.mark.parametrize(
    "args",
    [
        pytest.param(("--template", "stage", "--repo", REPO), id="stage-without-item"),
        pytest.param(("--template", "stage", "--item", "7"), id="stage-without-repo"),
        pytest.param(("--template", "runner", "--repo", REPO, "--item", "7"), id="item-on-runner"),
        pytest.param(("--item", "7"), id="item-on-default"),
    ],
)
def test_the_item_goes_with_the_stage_template_and_its_repository(
    cluster_jobs: JobCluster, args: tuple[str, ...]
) -> None:
    result = _run(*args, "--", *STAGE_ARGS)

    assert (result.exit_code, cluster_jobs.calls) == (1, [])


def test_the_dry_run_of_the_stage_template_names_its_cronjob_and_its_labels() -> None:
    result = _run("--template", "stage", "--repo", REPO, "--item", "7", "--dry-run", "--", "x")

    assert result.exit_code == 0, result.output
    assert "GET cronjob devops/roadmap-stage" in result.output
    assert "roadmap.devops-cli/item=7" in result.output
