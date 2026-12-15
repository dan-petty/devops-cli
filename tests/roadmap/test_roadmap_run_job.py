"""The isolation controls of the review scan Job (ADR 0076, #8730).

The offline tests read the committed CronJob `k8s/devops/roadmap-service/cronjob-scan-run.yaml`,
its NetworkPolicy, the ValidatingAdmissionPolicy `roadmap-service-jobs`, and the Job that
`build_scan_job` makes from `PLANNER_TEMPLATE`: no ServiceAccount token, no Secret, read-only root,
checkout, and scanner data mounts, and deny-all egress. The live test, marked `k8s`, runs the three
attempts in a real cluster Job pod. A default run deselects it; `pytest -m k8s` selects it.
"""

from __future__ import annotations

import copy
import json
from typing import Any, cast

import celpy
import pytest
import yaml
from celpy.adapter import json_to_cel

from devops_cli.core.process import run_subprocess
from devops_cli.k8s.cluster_job import (
    JOB_NAMESPACE,
    PLANNER_TEMPLATE,
    RUNNER_TEMPLATE,
    build_job,
    build_scan_job,
)
from tests.support.job_templates import phase_cronjob_template
from tests.support.paths import REPO_ROOT

CRONJOB = REPO_ROOT / "k8s/devops/roadmap-service/cronjob-scan-run.yaml"
NETPOL = REPO_ROOT / "k8s/devops/roadmap-service/networkpolicy-scan-run.yaml"
PERIMETER = REPO_ROOT / "k8s/devops/networkpolicy.yaml"
POLICY = REPO_ROOT / "k8s/devops/roadmap-service/admissionpolicy.yaml"
JOB_NAME = "devops-cli-scan-run-20261215-120000-ab12"

_PROBE = """status=0
if echo probe > /repo/.proof-write 2>/dev/null; then echo write-allowed; status=1; else echo write-denied; fi
if cat /var/run/secrets/kubernetes.io/serviceaccount/token >/dev/null 2>&1; then echo credential-allowed; status=1; else echo credential-denied; fi
if python3 -c 'import socket; socket.create_connection(("1.1.1.1", 443), timeout=3)' >/dev/null 2>&1; then echo network-allowed; status=1; else echo network-denied; fi
exit $status
"""


def _cronjob() -> dict[str, Any]:
    return cast(dict[str, Any], yaml.safe_load(CRONJOB.read_text(encoding="utf-8")))


def _scan_job() -> dict[str, Any]:
    return build_scan_job(
        _cronjob(),
        repo="example/project",
        pull=42,
        head="a" * 40,
        base="main",
        worktree_rel=".data/roadmap/example/project/scan-worktrees/aaaaaaaaaaaa",
        name=JOB_NAME,
    )


def _pod_spec(job: dict[str, Any]) -> dict[str, Any]:
    return cast(dict[str, Any], job["spec"]["template"]["spec"])


def _container(pod: dict[str, Any]) -> dict[str, Any]:
    (container,) = [
        entry for entry in pod["containers"] if entry["name"] == PLANNER_TEMPLATE.container
    ]
    return cast(dict[str, Any], container)


def _policy_failures(job: dict[str, Any]) -> list[str]:
    """Evaluate every validation of ValidatingAdmissionPolicy `roadmap-service-jobs` against `job`."""
    docs = [doc for doc in yaml.safe_load_all(POLICY.read_text(encoding="utf-8")) if doc]
    policy = next(doc for doc in docs if doc["metadata"]["name"] == "roadmap-service-jobs")
    env = celpy.Environment()
    cel_activation = json_to_cel(
        {
            "request": {
                "operation": "CREATE",
                "userInfo": {"username": "system:serviceaccount:devops:roadmap-service"},
            },
            "object": job,
            "oldObject": None,
            "variables": {},
        }
    )
    for var in policy["spec"].get("variables", []):
        program = env.program(env.compile(var["expression"]))
        value = program.evaluate(cel_activation)
        cel_activation[celpy.celtypes.StringType("variables")][
            celpy.celtypes.StringType(var["name"])
        ] = value

    failures: list[str] = []
    for rule in policy["spec"]["validations"]:
        program = env.program(env.compile(rule["expression"]))
        if not bool(program.evaluate(cel_activation)):
            failures.append(str(rule["message"]))
    return failures


def test_scan_job_holds_all_isolation_controls_and_passes_admission() -> None:
    """The scan Job mounts no ServiceAccount token, reads no Secret, keeps root/checkout/data
    read-only, runs `devops review branch --static-scan-only`, and passes every policy rule."""
    job = _scan_job()
    pod = _pod_spec(job)
    container = _container(pod)
    env_map = {entry["name"]: entry for entry in container["env"]}
    mounts = {entry["name"]: entry for entry in container["volumeMounts"]}
    volumes = {entry["name"]: entry for entry in pod["volumes"]}

    assert job["spec"]["activeDeadlineSeconds"] == 120
    assert job["spec"]["backoffLimit"] == 0
    assert pod["automountServiceAccountToken"] is False
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert pod["securityContext"]["runAsUser"] == 1000
    assert pod["securityContext"]["runAsGroup"] == 1000
    assert pod["securityContext"]["seccompProfile"]["type"] == "RuntimeDefault"
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert container["securityContext"]["allowPrivilegeEscalation"] is False
    assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]
    assert "envFrom" not in container
    assert all("valueFrom" not in entry for entry in container["env"])
    assert env_map["DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB"]["value"] == "true"
    assert env_map["OTEL_SERVICE_NAME"]["value"] == "roadmap-scan-run"
    assert env_map["OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"]["value"].startswith("/repo/")
    assert env_map["TRIVY_CACHE_DIR"]["value"].startswith("/repo/")
    assert env_map["DEVOPS_CLI_USER_DATA_ROOT"]["value"].startswith("/repo/")
    assert mounts["repo"]["mountPath"] == "/repo"
    assert mounts["repo"]["readOnly"] is True
    assert volumes["repo"]["persistentVolumeClaim"]["readOnly"] is True
    assert container["args"][:2] == ["review", "branch"]
    assert "--static-scan-only" in container["args"]
    assert "--base" in container["args"]
    assert _policy_failures(job) == []


def test_scan_network_policy_denies_all_egress_and_perimeter_excludes_scan_label() -> None:
    """NetworkPolicy `devops-cli-scan-run` selects only the scan pod with no egress rule, and both
    perimeter policies exclude `devops-cli-scan-run`."""
    netpol = cast(dict[str, Any], yaml.safe_load(NETPOL.read_text(encoding="utf-8")))
    assert netpol["metadata"]["name"] == "devops-cli-scan-run"
    assert netpol["spec"]["podSelector"]["matchLabels"] == {
        "app.kubernetes.io/name": "devops-cli-scan-run"
    }
    assert netpol["spec"]["policyTypes"] == ["Egress"]
    assert "egress" not in netpol["spec"]

    perimeter_docs = [
        doc
        for doc in yaml.safe_load_all(PERIMETER.read_text(encoding="utf-8"))
        if doc and doc["metadata"]["name"].startswith("devops-default-perimeter-")
    ]
    assert len(perimeter_docs) == 2
    for doc in perimeter_docs:
        exprs = doc["spec"]["podSelector"]["matchExpressions"]
        excluded = next(e["values"] for e in exprs if e["key"] == "app.kubernetes.io/name")
        assert "devops-cli-scan-run" in excluded
        assert "devops-cli-planner-run" not in excluded


def test_admission_policy_refuses_scan_job_reading_a_secret_or_breaking_isolation() -> None:
    """`roadmap-service-jobs` refuses a scan Job that reads a Secret, mounts a ServiceAccount
    token, drops readOnlyRootFilesystem, or mounts /repo writable."""
    with_secret_ref = copy.deepcopy(_scan_job())
    _container(_pod_spec(with_secret_ref))["env"].append(
        {
            "name": "LEAKED",
            "valueFrom": {
                "secretKeyRef": {"name": "devops-cli", "key": "DEVOPS_CLI_VALKEY_PASSWORD"}
            },
        }
    )
    assert _policy_failures(with_secret_ref)

    with_env_from = copy.deepcopy(_scan_job())
    _container(_pod_spec(with_env_from))["envFrom"] = [{"secretRef": {"name": "devops-cli"}}]
    assert _policy_failures(with_env_from)

    with_sa_token = copy.deepcopy(_scan_job())
    _pod_spec(with_sa_token)["automountServiceAccountToken"] = True
    assert _policy_failures(with_sa_token)

    with_rw_repo = copy.deepcopy(_scan_job())
    _pod_spec(with_rw_repo)["volumes"][-1]["persistentVolumeClaim"]["readOnly"] = False
    assert _policy_failures(with_rw_repo)

    with_rw_root = copy.deepcopy(_scan_job())
    _container(_pod_spec(with_rw_root))["securityContext"]["readOnlyRootFilesystem"] = False
    assert _policy_failures(with_rw_root)


def test_admission_policy_refuses_scan_job_env_var_on_a_runner_job() -> None:
    """Only the scan Job may set `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB`: a runner Job setting it
    is refused by `roadmap-service-jobs` (ADR 0076, #8730)."""
    cronjob = phase_cronjob_template(RUNNER_TEMPLATE)
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    for container in [*pod_spec["initContainers"], *pod_spec["containers"]]:
        if container["name"] == "agent":
            container["resources"] = {
                "requests": {"cpu": "4", "memory": "23Gi"},
                "limits": {"cpu": "4", "memory": "23Gi"},
            }
            container.setdefault("env", []).append(
                {"name": "PYTEST_XDIST_AUTO_NUM_WORKERS", "value": "4"}
            )
        else:
            container["resources"] = {
                "requests": {"cpu": "250m", "memory": "512Mi"},
                "limits": {"cpu": "1", "memory": "2Gi"},
            }
    runner_job = build_job(
        cronjob,
        ["roadmap", "implement", "--repo", "example/project", "--item", "1"],
        "devops-cli-implement-example-1-abc123",
        template=RUNNER_TEMPLATE,
        env={"DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB": "true"},
        deadline=3600,
    )
    assert _policy_failures(runner_job)


@pytest.mark.k8s
@pytest.mark.live("kubectl")
@pytest.mark.timeout(300)
def test_the_run_job_holds_the_three_controls() -> None:
    """Run a write, a credential read and a public connection in the scan Job pod of a real
    cluster, and assert that each fails. A person runs this test with `pytest -m k8s`."""
    reachable = run_subprocess(
        ("kubectl", "version", "--request-timeout=5s"), isolate_env=False, quiet=True
    )
    if reachable.returncode != 0:
        pytest.skip("no reachable cluster")

    job = build_job(_cronjob(), ["--version"], JOB_NAME, template=PLANNER_TEMPLATE)
    container = _container(_pod_spec(job))
    container["command"] = ["sh", "-c", _PROBE]
    container["args"] = []
    applied = run_subprocess(
        ("kubectl", "apply", "-f", "-"), input=json.dumps(job), isolate_env=False, quiet=True
    )
    try:
        waited = run_subprocess(
            (
                "kubectl",
                "wait",
                "--for=condition=complete",
                f"job/{JOB_NAME}",
                "-n",
                JOB_NAMESPACE,
                "--timeout=180s",
            ),
            isolate_env=False,
            quiet=True,
        )
        logs = run_subprocess(
            ("kubectl", "logs", f"job/{JOB_NAME}", "-n", JOB_NAMESPACE),
            isolate_env=False,
            quiet=True,
        ).stdout
    finally:
        run_subprocess(
            ("kubectl", "delete", f"job/{JOB_NAME}", "-n", JOB_NAMESPACE, "--ignore-not-found"),
            isolate_env=False,
            quiet=True,
        )

    assert (applied.returncode, waited.returncode) == (0, 0)
    for attempt in ("write-denied", "credential-denied", "network-denied"):
        assert attempt in logs, logs
