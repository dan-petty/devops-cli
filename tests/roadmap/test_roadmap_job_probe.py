"""The Service sends one dry-run create for each Job kind, and the gauge of the refused creates
shows what the API server said (#9493).

The Kubernetes API is faked at its edge (`FakeCluster`). The CronJob templates have the shape that
`build_job` reads (`tests.support.job_templates`), not the values of a committed manifest.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest

from devops_cli.config.constants import CONST_SERVICE_METRIC_JOB_CREATE_REFUSED
from devops_cli.config.settings import (
    GitHubAppConfig,
    InfraConfig,
    InfraRepoConfig,
    ServiceConfig,
    Settings,
)
from devops_cli.exceptions.k8s import ClusterJobError, ClusterJobExistsError
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE, STAGE_TEMPLATE
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap import job_launcher
from devops_cli.roadmap.job_launcher import launch
from devops_cli.roadmap.job_probe import probe_units, run_job_probe
from devops_cli.telemetry.metrics import GLOBAL_METRICS
from tests.support.fakes.kubernetes import FakeCluster, api_exception
from tests.support.job_templates import cronjob_template, phase_cronjob_template

REPO = "example-org/app"
INFRA_REPO = "example-org/infra"
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
CRONJOBS = ("batch", "v1", "cronjobs")
JOBS = ("batch", "v1", "jobs")
KINDS = (
    ServiceRow.STAGE,
    ServiceRow.IMPLEMENT,
    ServiceRow.FIX_CHECKS,
    ServiceRow.FIX_CONFLICT,
    ServiceRow.DOCS_AUDIT,
    ServiceRow.INFRA_PLAN,
    ServiceRow.INFRA_APPLY,
)


@pytest.fixture(autouse=True)
def gauges() -> None:
    """Each test reads the gauges of its own run."""
    GLOBAL_METRICS.reset()


@pytest.fixture
def kube(cluster: FakeCluster) -> FakeCluster:
    cluster.custom_objects.objects[CRONJOBS] = [
        phase_cronjob_template(RUNNER_TEMPLATE),
        cronjob_template(STAGE_TEMPLATE),
    ]
    return cluster


def _settings(*, repos: tuple[str, ...] = (REPO, "example-org/other")) -> Settings:
    return Settings(
        service=ServiceConfig(
            repos=list(repos),
            github_app=GitHubAppConfig(app_id=1, installation_ids={"example-org": 2}, slug="bot"),
        ),
        infra=InfraConfig(repos=[InfraRepoConfig(repo=INFRA_REPO)]),
    )


def _gauge(row: ServiceRow, repo: str = REPO) -> float:
    return GLOBAL_METRICS.get_gauge(
        CONST_SERVICE_METRIC_JOB_CREATE_REFUSED, labels={"row": row.value, "repo": repo}
    )


def _sent(kube: FakeCluster) -> list[dict[str, Any]]:
    return [
        kwargs
        for method, kwargs in kube.custom_objects.calls
        if method == "create_namespaced_custom_object"
    ]


def _row(body: dict[str, Any]) -> str:
    component: str = body["metadata"]["labels"]["app.kubernetes.io/component"]
    return component.removeprefix("roadmap-")


def _unnamed(body: dict[str, Any]) -> str:
    """The body with its name replaced, also where the env repeats it as `service.instance.id`."""
    name = body["metadata"]["name"]
    text = json.dumps(body, sort_keys=True).replace(name, "<name>")
    return text.replace(name.removesuffix("-real"), "<name>")


def _refuse_stage(kube: FakeCluster, status: int = 403) -> list[int]:
    """The policy refuses a Job whose name starts with the prefix of a stage Job, while the
    returned list holds a status. Clear the list and the policy admits it."""
    refusing = [status]
    original = kube.custom_objects.create_namespaced_custom_object

    def create(*args: Any, **kwargs: Any) -> Any:
        body = args[4]
        if refusing and body["metadata"]["name"].startswith("devops-cli-stage-"):
            raise api_exception(
                refusing[0], "Forbidden", message="A stage Job sets only the plain env"
            )
        return original(*args, **kwargs)

    kube.custom_objects.create_namespaced_custom_object = create  # type: ignore[method-assign]
    return refusing


def test_the_probe_sends_one_dry_run_create_for_each_job_kind_and_makes_no_job(
    kube: FakeCluster,
) -> None:
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    sent = _sent(kube)
    assert (
        sorted(_row(call["body"]) for call in sent),
        {call["dry_run"] for call in sent},
        kube.custom_objects.objects.get(JOBS, []),
    ) == (sorted(row.value for row in KINDS), {"All"}, [])


def test_the_probe_uses_the_first_repository_of_the_row(kube: FakeCluster) -> None:
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    repos = {
        _row(call["body"]): call["body"]["metadata"]["annotations"]["roadmap.devops-cli/repository"]
        for call in _sent(kube)
        if "roadmap.devops-cli/repository" in call["body"]["metadata"].get("annotations", {})
    }
    assert {row: repo for row, repo in repos.items() if row in {"infra-plan", "infra-apply"}} == {
        "infra-plan": INFRA_REPO,
        "infra-apply": INFRA_REPO,
    }
    assert {repo for row, repo in repos.items() if row not in {"infra-plan", "infra-apply"}} <= {
        REPO
    }


def test_a_probe_name_keeps_the_prefix_of_its_kind_and_no_two_probes_share_one(
    kube: FakeCluster,
) -> None:
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    names = {_row(call["body"]): call["body"]["metadata"]["name"] for call in _sent(kube)}
    assert (
        all(name.startswith(f"devops-cli-{row}-") for row, name in names.items()),
        len(set(names.values())),
    ) == (True, len(KINDS))


@pytest.mark.parametrize("row", [row for row in KINDS if row is not ServiceRow.STAGE])
def test_the_body_of_a_runner_probe_equals_the_body_of_a_real_launch_except_the_name(
    kube: FakeCluster, row: ServiceRow
) -> None:
    unit = probe_units(_settings(), NOW)[row]

    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)
    launch(ClusterJobs(), replace(unit, name=f"{unit.name}-real"))

    probe_body = next(call["body"] for call in _sent(kube) if _row(call["body"]) == row.value)
    (real_body,) = [
        call["body"] for call in _sent(kube) if call["body"]["metadata"]["name"].endswith("-real")
    ]
    assert _unnamed(probe_body) == _unnamed(real_body)


def test_a_403_for_the_stage_kind_sets_the_gauge_of_the_stage_row_and_no_other_row(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    _refuse_stage(kube)

    with caplog.at_level(logging.ERROR, logger="devops_cli.roadmap.job_launcher"):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert [
        (row.value, _gauge(row, INFRA_REPO if "infra" in row.value else REPO)) for row in KINDS
    ] == [
        ("stage", 1.0),
        ("implement", 0.0),
        ("fix-checks", 0.0),
        ("fix-conflict", 0.0),
        ("docs-audit", 0.0),
        ("infra-plan", 0.0),
        ("infra-apply", 0.0),
    ]
    (line,) = [record for record in caplog.records if record.levelno == logging.ERROR]
    message = line.getMessage()
    assert (
        "A stage Job sets only the plain env" in message,
        "stage" in message,
        REPO in message,
    ) == (
        True,
        True,
        True,
    )


def test_a_422_sets_the_gauge_and_the_next_accepted_probe_clears_it(kube: FakeCluster) -> None:
    refusing = _refuse_stage(kube, status=422)
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)
    refused = _gauge(ServiceRow.STAGE)

    refusing.clear()
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert (refused, _gauge(ServiceRow.STAGE)) == (1.0, 0.0)


def test_a_probe_name_that_exists_is_no_refusal(kube: FakeCluster) -> None:
    """A dry-run create of a name that exists gets 409 and no admission decision."""
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(409, "Conflict"))

    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert [_gauge(row, INFRA_REPO if "infra" in row.value else REPO) for row in KINDS] == [0.0] * 7


def test_a_failure_to_reach_the_api_is_raised_and_sets_no_gauge(kube: FakeCluster) -> None:
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(500, "Server Error"))

    with pytest.raises(ClusterJobError, match="HTTP 500"):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert _gauge(ServiceRow.STAGE) == 0.0


def test_a_failed_create_of_one_kind_does_not_stop_the_other_kinds(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    original = kube.custom_objects.create_namespaced_custom_object
    sent: list[str] = []

    def create(*args: Any, **kwargs: Any) -> Any:
        body = args[4]
        sent.append(_row(body))
        if len(sent) == 2:
            raise api_exception(500, "Server Error")
        return original(*args, **kwargs)

    kube.custom_objects.create_namespaced_custom_object = create  # type: ignore[method-assign]

    with caplog.at_level(logging.ERROR), pytest.raises(ClusterJobError, match="HTTP 500"):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert sorted(sent) == sorted(row.value for row in KINDS)
    failed = [r for r in caplog.records if r.levelno == logging.ERROR and "HTTP 500" in r.message]
    assert len(failed) == 1
    assert REPO in failed[0].message or INFRA_REPO in failed[0].message


def test_a_missing_stage_cronjob_leaves_the_six_runner_kinds_probed(kube: FakeCluster) -> None:
    kube.custom_objects.objects[CRONJOBS] = [phase_cronjob_template(RUNNER_TEMPLATE)]

    with pytest.raises(ClusterJobError, match=STAGE_TEMPLATE.cronjob):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert sorted(_row(call["body"]) for call in _sent(kube)) == sorted(
        row.value for row in KINDS if row is not ServiceRow.STAGE
    )


def test_a_missing_runner_cronjob_leaves_the_stage_kind_probed(kube: FakeCluster) -> None:
    kube.custom_objects.objects[CRONJOBS] = [cronjob_template(STAGE_TEMPLATE)]

    with pytest.raises(ClusterJobError, match=RUNNER_TEMPLATE.cronjob):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert [_row(call["body"]) for call in _sent(kube)] == ["stage"]


def test_a_stage_cronjob_with_no_deadline_leaves_the_six_runner_kinds_probed(
    kube: FakeCluster, caplog: pytest.LogCaptureFixture
) -> None:
    stage = cronjob_template(STAGE_TEMPLATE)
    del stage["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"]
    kube.custom_objects.objects[CRONJOBS] = [phase_cronjob_template(RUNNER_TEMPLATE), stage]

    with caplog.at_level(logging.ERROR), pytest.raises(ClusterJobError, match="activeDeadline"):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert sorted(_row(call["body"]) for call in _sent(kube)) == sorted(
        row.value for row in KINDS if row is not ServiceRow.STAGE
    )
    assert [r for r in caplog.records if r.levelno == logging.ERROR and "stage" in r.message]


def test_a_runner_cronjob_with_no_pod_template_fails_the_runner_kinds_only(
    kube: FakeCluster,
) -> None:
    runner = phase_cronjob_template(RUNNER_TEMPLATE)
    del runner["spec"]["jobTemplate"]["spec"]["template"]
    kube.custom_objects.objects[CRONJOBS] = [runner, cronjob_template(STAGE_TEMPLATE)]

    with pytest.raises(ClusterJobError, match=r"spec\.jobTemplate\.spec\.template"):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert [_row(call["body"]) for call in _sent(kube)] == ["stage"]


def test_a_round_reads_each_cronjob_once_and_sends_seven_creates(kube: FakeCluster) -> None:
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    calls = kube.custom_objects.calls
    reads = [kwargs for method, kwargs in calls if method == "get_namespaced_custom_object"]
    assert (len(reads), len(_sent(kube))) == (2, 7)


def test_a_failed_read_of_the_runner_cronjob_is_made_once_and_fails_the_six_runner_kinds(
    kube: FakeCluster,
) -> None:
    kube.custom_objects.objects[CRONJOBS] = [cronjob_template(STAGE_TEMPLATE)]

    with pytest.raises(ClusterJobError, match=RUNNER_TEMPLATE.cronjob):
        run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    reads = [m for m, _ in kube.custom_objects.calls if m == "get_namespaced_custom_object"]
    assert len(reads) == 2


def test_a_repository_row_with_no_repository_is_not_probed(kube: FakeCluster) -> None:
    run_job_probe(ClusterJobs(), settings=_settings(repos=()), now=NOW)

    assert sorted(_row(call["body"]) for call in _sent(kube)) == ["infra-apply", "infra-plan"]


def _unit() -> Any:
    return probe_units(_settings(), NOW)[ServiceRow.DOCS_AUDIT]


def test_a_real_create_that_gets_403_sets_the_gauge_of_its_row(kube: FakeCluster) -> None:
    unit = _unit()
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(403, "Forbidden"))

    with pytest.raises(ClusterJobError, match="HTTP 403"):
        launch(ClusterJobs(), unit)

    assert (_gauge(ServiceRow.DOCS_AUDIT), _gauge(ServiceRow.IMPLEMENT)) == (1.0, 0.0)


def test_a_real_create_that_gets_409_does_not_set_the_gauge(kube: FakeCluster) -> None:
    unit = _unit()
    kube.custom_objects.fail("create_namespaced_custom_object", api_exception(409, "Conflict"))

    with pytest.raises(ClusterJobExistsError, match="exists"):
        launch(ClusterJobs(), unit)
    cleared = _gauge(ServiceRow.DOCS_AUDIT)
    GLOBAL_METRICS.set_gauge(
        CONST_SERVICE_METRIC_JOB_CREATE_REFUSED, 1.0, labels={"row": "docs-audit", "repo": REPO}
    )
    with pytest.raises(ClusterJobExistsError, match="exists"):
        launch(ClusterJobs(), unit)

    assert (cleared, _gauge(ServiceRow.DOCS_AUDIT)) == (0.0, 1.0)


def test_a_real_create_that_the_api_accepts_clears_the_gauge(kube: FakeCluster) -> None:
    GLOBAL_METRICS.set_gauge(
        CONST_SERVICE_METRIC_JOB_CREATE_REFUSED, 1.0, labels={"row": "docs-audit", "repo": REPO}
    )

    launch(ClusterJobs(), _unit())

    assert _gauge(ServiceRow.DOCS_AUDIT) == 0.0


def test_a_service_poll_pause_stops_launch_and_sets_no_refusal_while_the_probe_still_sends(
    kube: FakeCluster, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(job_launcher, "is_service_poll_paused", lambda: True)

    with pytest.raises(ClusterJobError, match="maintenance pause"):
        launch(ClusterJobs(), _unit())
    run_job_probe(ClusterJobs(), settings=_settings(), now=NOW)

    assert (
        len(_sent(kube)),
        [_gauge(row, INFRA_REPO if "infra" in row.value else REPO) for row in KINDS],
    ) == (len(KINDS), [0.0] * 7)
