"""The review scan Job is gone, and no pod of the Service can bring it back (ADR 0081, #11298).

The scan Job never ran: no code made it. This file is the only one outside the records that names
its parts. One test finds a name that comes back, and the others evaluate the CEL rules of the
ValidatingAdmissionPolicy `roadmap-service-jobs` with `cel-python` on the Job that the removed
builder made, and on a runner Job that takes one part of it.
"""

from __future__ import annotations

import re
import subprocess
from typing import Any

import pytest

from tests.k8s.test_roadmap_service_jobs_policy_brain_private_rules import (
    evaluate_policy,
    runner_job_from_manifest,
)
from tests.support.paths import REPO_ROOT

_SCAN_LABEL = "devops-cli-scan-run"
_REMOVED = re.compile(
    r"scan-run|scan-worktrees|scan_worktree|ClusterReviewScanner|ReviewScannerMissingError"
    r"|REVIEW_SCANNER_MISSING|in_scan_job|IN_SCAN_JOB|\breview-data\b|review-data-refresh"
    r"|\bscan Jobs?\b|planner run (?:Jobs?|pods?|CronJob)\b|devops-cli-planner-run|cronjob-planner-run"
)
# The records of what was: the changelog, the archived changes and the decision records. The
# fixtures and the devops-cli cases of the priority evaluation hold recorded texts of other days.
_RECORDS = (
    "CHANGELOG.md",
    "openspec/changes/archive/",
    "docs/adr/",
    "tests/fixtures/",
    "src/devops_cli/roadmap/intake_priority_cases.json",
)
_GIT_TIMEOUT_SECONDS = 30


def _tracked_files() -> list[str]:
    """Each file that git tracks or would add, less the records and this file."""
    listed = subprocess.run(
        ("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"),
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=_GIT_TIMEOUT_SECONDS,
    ).stdout.split("\0")
    this_file = "tests/invariants/test_no_review_scan_job.py"
    return [
        path
        for path in listed
        if path
        and path != this_file
        and not path.startswith(_RECORDS)
        and (REPO_ROOT / path).is_file()
    ]


def _scan_job() -> dict[str, Any]:
    """The Job that the removed builder made from CronJob `devops-cli-scan-run`."""
    labels = {
        "app.kubernetes.io/name": _SCAN_LABEL,
        "app.kubernetes.io/part-of": "devops-cli-stack",
    }
    size = {"cpu": "1", "memory": "2Gi"}
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {"name": "devops-cli-scan-42-aaaaaaaaaaaa", "labels": labels},
        "spec": {
            "backoffLimit": 0,
            "ttlSecondsAfterFinished": 86400,
            "activeDeadlineSeconds": 120,
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "restartPolicy": "Never",
                    "priorityClassName": "batch",
                    "serviceAccountName": "devops-cli",
                    "automountServiceAccountToken": False,
                    "securityContext": {
                        "runAsNonRoot": True,
                        "runAsUser": 1000,
                        "runAsGroup": 1000,
                        "fsGroup": 1000,
                        "seccompProfile": {"type": "RuntimeDefault"},
                    },
                    "containers": [
                        {
                            "name": "runner",
                            "image": "ghcr.io/dan-petty/devops-cli/runner:1.2.3",
                            "args": ["review", "branch", "--static-scan-only"],
                            "securityContext": {
                                "allowPrivilegeEscalation": False,
                                "readOnlyRootFilesystem": True,
                                "capabilities": {"drop": ["ALL"]},
                            },
                            "env": [
                                {
                                    "name": "DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB",
                                    "value": "true",
                                }
                            ],
                            "volumeMounts": [
                                {"name": "tmp", "mountPath": "/tmp"},  # noqa: S108  # a path inside the pod
                                {"name": "home", "mountPath": "/home/devops"},
                                {"name": "config", "mountPath": "/config", "readOnly": True},
                                {"name": "repo", "mountPath": "/repo", "readOnly": True},
                            ],
                            "resources": {"requests": dict(size), "limits": dict(size)},
                        }
                    ],
                    "volumes": [
                        {"name": "tmp", "emptyDir": {"sizeLimit": "512Mi"}},
                        {"name": "home", "emptyDir": {"sizeLimit": "512Mi"}},
                        _config_volume("devops-cli-config-sandbox"),
                        _CLAIM_VOLUME,
                    ],
                },
            },
        },
    }


_CLAIM_VOLUME: dict[str, Any] = {
    "name": "repo",
    "persistentVolumeClaim": {"claimName": "roadmap-service-home", "readOnly": True},
}


def _config_volume(configmap: str) -> dict[str, Any]:
    """Volume `config` with `configmap` as its first source."""
    return {
        "name": "config",
        "projected": {
            "sources": [
                {"configMap": {"name": configmap}},
                {"configMap": {"name": "devops-cli-config-overrides"}},
            ]
        },
    }


def _runner_job(part: str) -> dict[str, Any]:
    """The real runner Job with one part of the scan Job in place of its own."""
    job = runner_job_from_manifest()
    template = job["spec"]["template"]
    pod = template["spec"]
    agent = next(entry for entry in pod["initContainers"] if entry["name"] == "agent")
    if part == "label":
        template["metadata"]["labels"]["app.kubernetes.io/name"] = _SCAN_LABEL
    elif part == "claim":
        pod["volumes"].append(_CLAIM_VOLUME)
    elif part == "config":
        pod["volumes"] = [entry for entry in pod["volumes"] if entry["name"] != "config"]
        pod["volumes"].append(_config_volume("devops-cli-config-sandbox"))
    elif part == "scratch":
        pod["volumes"].append({"name": "tmp", "emptyDir": {}})
    elif part == "variable":
        agent["env"].append({"name": "DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB", "value": "true"})
    elif part == "size":
        size = {"cpu": "1", "memory": "2Gi"}
        agent["resources"] = {"requests": dict(size), "limits": dict(size)}
    return job


def _runner_job_with_a_credential(source: str) -> dict[str, Any]:
    """The real runner Job with one source of a credential that no container of it may have."""
    job = runner_job_from_manifest()
    pod = job["spec"]["template"]["spec"]
    agent = next(entry for entry in pod["initContainers"] if entry["name"] == "agent")
    if source == "token":
        pod["automountServiceAccountToken"] = True
    elif source == "secret":
        ref = {"name": "devops-cli", "key": "DEVOPS_CLI_VALKEY_PASSWORD"}
        name = "DEVOPS_CLI_VALKEY_PASSWORD"
        agent["env"].append({"name": name, "valueFrom": {"secretKeyRef": ref}})
    elif source == "envFrom":
        agent["envFrom"] = [{"secretRef": {"name": "devops-cli"}}]
    return job


@pytest.mark.live("git")
def test_no_file_names_a_part_of_the_review_scan_job() -> None:
    """The names of the CronJob, its NetworkPolicy, its class, its setting, its worktree folder
    and the daily Workflow `review-data` stay in the records alone."""
    hits = [
        f"{path}:{number}: {match.group(0)}"
        for path in _tracked_files()
        for number, line in enumerate(
            (REPO_ROOT / path).read_text(encoding="utf-8", errors="ignore").splitlines(), start=1
        )
        if (match := _REMOVED.search(line))
    ]

    assert hits == []


def test_admission_policy_refuses_the_scan_job() -> None:
    """The rules of the containers, the volumes, the label and the size each refuse the Job."""
    failures = evaluate_policy(_scan_job())

    refused = [
        rule
        for rule in (
            "must have the init containers prepare and agent",
            "The pod may have only the volumes",
            "The pod label app.kubernetes.io/name must be devops-cli-job",
            "must be a row of the size table",
        )
        if any(rule in message for message in failures)
    ]
    assert len(refused) == 4, failures


@pytest.mark.parametrize("part", ["label", "claim", "config", "scratch", "variable", "size"])
def test_admission_policy_refuses_a_runner_job_with_one_part_of_the_scan_job(part: str) -> None:
    """One rule refuses the runner Job when it takes one part of the scan Job, so no part of the
    removed shape stays open."""
    failures = evaluate_policy(_runner_job(part))

    assert len(failures) == 1, failures


@pytest.mark.parametrize("source", ["token", "secret", "envFrom"])
def test_admission_policy_keeps_the_credential_rules_on_a_runner_job(source: str) -> None:
    """The rules of the token, of a key of a Secret and of `envFrom` served the two shapes. Each
    still refuses the shape that stays."""
    failures = evaluate_policy(_runner_job_with_a_credential(source))

    assert len(failures) == 1, failures
