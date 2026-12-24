"""Jobs that run one devops command in the cluster, built from a suspended CronJob's template.

A suspended CronJob in namespace `devops` keeps the pod spec in git: its security context, the
keys of the `devops-cli` Secret, the config and the volumes. A Job made from it changes only the
container's args, its name, its labels and some environment values, so it passes the namespace's
`restricted` Pod Security and cannot drift from git. Three CronJobs are templates: `devops-cli`
for any command, `devops-cli-runner` for the implement job (#2667) and the fix-checks unit
(#5027), and `devops-cli-scan-run` for the review scan Job (ADR 0076, #8730). Only the implement Job of the
runner template carries the label `implement-repo`, which the implement lock lists.

The stage unit of one item is no Job (#6594, ADR 0052): it is an Argo Workflow of WorkflowTemplate
`roadmap-stage`. `stage_workflow` builds it with the name, the labels of ADR 0022 (the component
`roadmap-stage`, the owner, the repository and the item), the annotations and the arguments, and
nothing else in its `spec` but the reference to the template. The template keeps the pod in git.
"""

from __future__ import annotations

import copy
import hashlib
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from devops_cli.config.constants import (
    CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT,
    CONST_ROADMAP_IMPLEMENT_JOB_LABEL,
    CONST_RUNNER_PHASE_AGENT,
    CONST_RUNNER_PHASE_PREPARE,
    CONST_RUNNER_PHASE_PUBLISH,
    CONST_RUNNER_PHASE_RUN_DIR,
)
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.repo_ref import RepoRef, ServiceRow

JOB_NAMESPACE = "devops"
JOB_NAME_LABEL = "app.kubernetes.io/name"
JOB_NAME_LABEL_VALUE = "devops-cli-job"
# Set on every pod by the Job controller.
JOB_POD_SELECTOR_LABEL = "batch.kubernetes.io/job-name"
# Set on every pod by the Argo controller, with the name of its Workflow as the value.
WORKFLOW_POD_SELECTOR_LABEL = "workflows.argoproj.io/workflow"
# The WorkflowTemplate of the stage unit (k8s/devops/workflowtemplate-stage.yaml).
STAGE_WORKFLOW_TEMPLATE = "roadmap-stage"
# The WorkflowTemplate of the implement unit (k8s/devops/workflowtemplate-roadmap-implement.yaml).
IMPLEMENT_WORKFLOW_TEMPLATE = "roadmap-implement"
# The WorkflowTemplate of the per-item alternatives unit (#4573).
ALTERNATIVES_WORKFLOW_TEMPLATE = "roadmap-alternatives"
# The WorkflowTemplate of the intake and scoped intake unit (#4567).
INTAKE_WORKFLOW_TEMPLATE = "roadmap-intake"
# The WorkflowTemplate of the task unit of one item (#10748).
TASK_WORKFLOW_TEMPLATE = "roadmap-task"
# The WorkflowTemplate of the per-item refine unit (#4568).
REFINE_WORKFLOW_TEMPLATE = "roadmap-refine"
# The WorkflowTemplate of the reconcile sweep (#4574).
SWEEP_WORKFLOW_TEMPLATE = "roadmap-sweep"
# The WorkflowTemplate of the one-shot metrics runner (#4574).
METRICS_WORKFLOW_TEMPLATE = "roadmap-metrics"
# The labels of ADR 0022, section 3, on the Job of a row of the Service and on its pod.
COMPONENT_LABEL = "app.kubernetes.io/component"
PART_OF_LABEL = "app.kubernetes.io/part-of"
PART_OF_LABEL_VALUE = "devops-cli-stack"
MANAGED_BY_LABEL = "app.kubernetes.io/managed-by"
MANAGED_BY_LABEL_VALUE = "devops-cli"
OWNER_LABEL = "roadmap.devops-cli/owner"
REPO_LABEL = "roadmap.devops-cli/repo"
ITEM_LABEL = "roadmap.devops-cli/item"
# The name of the webhook event of a sweep, from the fixed list `SWEEP_EVENTS`, or empty (#11132).
EVENT_LABEL = "roadmap.devops-cli/event"
REPOSITORY_ANNOTATION = "roadmap.devops-cli/repository"
# The branch of the item and the clone path of the round that submits the Job (#4621). They are
# annotations, not labels: a branch holds characters that a label value refuses, and the
# Service dashboard reads them from `kube_job_annotations`.
BRANCH_ANNOTATION = "roadmap.devops-cli/branch"
WORKTREE_ANNOTATION = "roadmap.devops-cli/worktree"
# The input key of a fix unit (`<pr>:<head>:<check>`), its attempt, and the outcome that the
# Service read from the result line of an ended unit (#5027).
UNIT_KEY_ANNOTATION = "roadmap.devops-cli/unit-key"
ATTEMPT_ANNOTATION = "roadmap.devops-cli/attempt"
OUTCOME_ANNOTATION = "roadmap.devops-cli/outcome"


@dataclass(frozen=True)
class JobTemplate:
    """A CronJob that Jobs come from: its name, which also starts the name of each Job, and the
    name of the container whose args a Job changes."""

    cronjob: str
    container: str


# The init containers of a runner Job on the phases, in the order that they run (#3700).
_PHASE_INITS = (CONST_RUNNER_PHASE_PREPARE, CONST_RUNNER_PHASE_AGENT)

DEFAULT_TEMPLATE = JobTemplate(cronjob="devops-cli", container="devops-cli")
RUNNER_TEMPLATE = JobTemplate(cronjob="devops-cli-runner", container="runner")
RUNNER_DOCS_AUDIT_TEMPLATE = JobTemplate(cronjob="devops-cli-runner-docs-audit", container="runner")
RUNNER_FIX_CONFLICT_TEMPLATE = JobTemplate(
    cronjob="devops-cli-runner-fix-conflict", container="runner"
)
RUNNER_INFRA_PLAN_TEMPLATE = JobTemplate(cronjob="devops-cli-runner-infra-plan", container="runner")
RUNNER_TEMPLATES: frozenset[JobTemplate] = frozenset(
    {
        RUNNER_TEMPLATE,
        RUNNER_DOCS_AUDIT_TEMPLATE,
        RUNNER_FIX_CONFLICT_TEMPLATE,
        RUNNER_INFRA_PLAN_TEMPLATE,
    }
)
PLANNER_TEMPLATE = JobTemplate(cronjob="devops-cli-scan-run", container="runner")
SCAN_TEMPLATE = PLANNER_TEMPLATE
# The Job of `devops k8s valkey-roadmap-check`, which runs the store rows in namespace devops as
# the ACL users router, sweep and metrics (#9468). `TemplateName` has no member for it, so
# `devops k8s run-job` cannot start it with other args.
VALKEY_ROADMAP_CHECK_TEMPLATE = JobTemplate(cronjob="valkey-roadmap-check", container="check")
# The pod label of a review scan Job: the deny-all NetworkPolicy and the admission policy select
# it, and no egress allow policy does (ADR 0076, #8730).
SCAN_NAME_LABEL_VALUE = "devops-cli-scan-run"
PLANNER_NAME_LABEL_VALUE = SCAN_NAME_LABEL_VALUE
# The component of the runner and stage Jobs and of their pods: `roadmap-<row>` (ADR 0022).
RUNNER_COMPONENT = f"roadmap-{ServiceRow.IMPLEMENT}"
STAGE_COMPONENT = f"roadmap-{ServiceRow.STAGE}"
ALTERNATIVES_COMPONENT = f"roadmap-{ServiceRow.ALTERNATIVES}"
INTAKE_COMPONENT = f"roadmap-{ServiceRow.INTAKE}"
TASK_COMPONENT = f"roadmap-{ServiceRow.TASK}"
REFINE_COMPONENT = f"roadmap-{ServiceRow.REFINE}"
SWEEP_COMPONENT = f"roadmap-{ServiceRow.SWEEP}"
METRICS_COMPONENT = f"roadmap-{ServiceRow.METRICS}"
FIX_CHECKS_COMPONENT = f"roadmap-{ServiceRow.FIX_CHECKS}"
FIX_CONFLICT_COMPONENT = f"roadmap-{ServiceRow.FIX_CONFLICT}"
REVIEW_COMPONENT = f"roadmap-{ServiceRow.REVIEW}"
# The components of the Jobs that run a model: they share the limit `roadmap.model_jobs` (#5027, #5028, #7426).
MODEL_COMPONENTS = frozenset(
    {
        RUNNER_COMPONENT,
        STAGE_COMPONENT,
        FIX_CHECKS_COMPONENT,
        FIX_CONFLICT_COMPONENT,
        REVIEW_COMPONENT,
    }
)
# The model components whose pod takes a large part of the memory of a node, so another pod of the
# same node waits for its end (#11248).
LARGE_MODEL_COMPONENTS = frozenset(
    {
        RUNNER_COMPONENT,
        STAGE_COMPONENT,
        FIX_CHECKS_COMPONENT,
        f"roadmap-{ServiceRow.INFRA_APPLY}",
    }
)
# The rows that reach the cluster nodes over SSH with the infra key (#9286): only their `agent`
# container mounts Secret `infra-ssh-key`, and only their pod carries the SSH egress label. The key
# stays out of the shared CronJob, so the `agent` of every other row never holds it.
INFRA_SSH_ROWS = frozenset({ServiceRow.INFRA_PLAN, ServiceRow.INFRA_APPLY})
# The Secret, the writable `.ssh` emptyDir, and the key subPath of the infra SSH key: the same
# layout the infra-drift Workflow uses (#9286, #9624).
INFRA_SSH_SECRET = "infra-ssh-key"  # noqa: S105  # nosec B105 # the name of the Secret, not a value; nothing here is a credential
INFRA_SSH_VOLUME = "infra-ssh-key"
INFRA_SSH_DIR_VOLUME = "ssh-dir"
INFRA_SSH_MOUNT_PATH = "/home/devops/.ssh"
INFRA_SSH_KEY_NAME = "id_ed25519"
INFRA_SSH_KEY_FILE = f"{INFRA_SSH_MOUNT_PATH}/{INFRA_SSH_KEY_NAME}"
INFRA_SSH_KEY_VARIABLE = "ANSIBLE_SSH_PRIVATE_KEY_FILE"
# The pod label of the SSH egress of an infra row: NetworkPolicy `runner-infra-ssh-egress` selects
# it, and no other pod carries it (#9286).
EGRESS_LABEL = "roadmap.devops-cli/egress"
INFRA_SSH_EGRESS = "infra-ssh"
# Cluster access for the `infra-apply` runner Job (#9618): dedicated ServiceAccount, projected
# 3600-second service account token + kube-root-ca.crt, and in-cluster kubeconfig ConfigMap,
# mounted read-only with `KUBECONFIG` on `agent` only. `prepare` and `publish` hold the GitHub
# App key and never receive Kubernetes credentials.
INFRA_APPLY_SERVICE_ACCOUNT = "devops-cli-infra-apply"
INFRA_TOKEN_VOLUME = "infra-token"  # noqa: S105  # nosec B105 # Kubernetes volume name, not a credential value
INFRA_TOKEN_MOUNT_PATH = "/var/run/secrets/kubernetes.io/infra-token"  # noqa: S105  # nosec B105 # mount path, not a credential
INFRA_TOKEN_EXPIRATION_SECONDS = 3600
INFRA_CA_CONFIGMAP = "kube-root-ca.crt"
INFRA_KUBECONFIG_CONFIGMAP = "devops-cli-infra-kubeconfig"
INFRA_KUBECONFIG_VOLUME = "kubeconfig"
INFRA_KUBECONFIG_MOUNT_PATH = "/etc/devops-cli/kubeconfig"
INFRA_KUBECONFIG_FILE = f"{INFRA_KUBECONFIG_MOUNT_PATH}/config"
INFRA_KUBECONFIG_VARIABLE = "KUBECONFIG"
# The ConfigMap of the brain private rules (#10892): volume `config` of a runner Job projects it
# as a third source when `roadmap.brain.private_rules_path` is set, and the ValidatingAdmissionPolicy
# `roadmap-service-jobs` admits it as the only third source of that volume.
BRAIN_PRIVATE_RULES_CONFIGMAP = "brain-private-rules"


class TemplateName(StrEnum):
    """The `--template` values of `devops k8s run-job`."""

    DEFAULT = "default"
    RUNNER = "runner"

    @property
    def template(self) -> JobTemplate:
        return {
            TemplateName.DEFAULT: DEFAULT_TEMPLATE,
            TemplateName.RUNNER: RUNNER_TEMPLATE,
        }[self]


def job_name(now: datetime | None = None, template: JobTemplate = DEFAULT_TEMPLATE) -> str:
    """`<cronjob>-<UTC yyyymmdd-hhmmss>-<4 hex>`."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d-%H%M%S")
    return f"{template.cronjob}-{stamp}-{secrets.token_hex(2)}"


def repository_label(repo: str) -> str:
    """The value of the Job label `implement-repo` for `repo`: a digest, since `owner/name` is no
    label value. The Service and `devops k8s run-job` label the runner Jobs of a repository with
    it, and both list the Jobs by it. GitHub names are not case sensitive, so every spelling of a
    name has one label."""
    return hashlib.sha256(repo.casefold().encode("utf-8")).hexdigest()[:16]


def runner_job_name(repo: RepoRef, item: int | None = None) -> str:
    """The ad hoc name of the runner Job: `devops-cli-implement-<slug>-<item>-<6 hex>` (or with no
    item, `devops-cli-implement-<slug>-<6 hex>`), 63 characters at most (ADR 0022)."""
    return repo.adhoc_name(ServiceRow.IMPLEMENT.value, item)


def runner_job_labels(repo: RepoRef, item: int | None = None) -> dict[str, str]:
    """The labels of the runner Job of `repo` and of its pod: the component, part-of, managed-by,
    owner, repository, item (when given), and the legacy implement-repo label."""
    labels = {
        COMPONENT_LABEL: RUNNER_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
        CONST_ROADMAP_IMPLEMENT_JOB_LABEL: repo.id,
    }
    if item is not None:
        labels[ITEM_LABEL] = str(item)
    return labels


def stage_job_name(repo: RepoRef, item: int, plan_key: str) -> str:
    """The name of the stage Workflow of `item` for the plan input `plan_key`, such as the hash of
    the text of the item: `devops-cli-stage-<slug>-<item>-<10 hex>`, 63 characters at most. The
    same inputs give the same name, so a second create of the Workflow gets 409 (ADR 0022)."""
    return repo.unit_name(ServiceRow.STAGE, plan_key, item)


def stage_job_labels(repo: RepoRef, item: int) -> dict[str, str]:
    """The labels of the stage Workflow of `item`: the component, part-of, managed-by, owner,
    repository and item."""
    return {
        COMPONENT_LABEL: STAGE_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
        ITEM_LABEL: str(item),
    }


def stage_job_annotations(branch: str, worktree: str) -> dict[str, str]:
    """The annotations of the stage Workflow of an item: the branch of the item and the clone path
    of the round that submits it (#4621)."""
    return {BRANCH_ANNOTATION: branch, WORKTREE_ANNOTATION: worktree}


def stage_jobs_selector() -> dict[str, str]:
    """The label that selects each stage Workflow of every repository and no other unit: the
    component of `stage_job_labels`. The stage row of the Service lists its Workflows by it, counts
    them against `roadmap.stage.jobs`, and takes the Workflows of its repository by their owner and
    repository labels (#4559). It is the lock of the row."""
    return {COMPONENT_LABEL: STAGE_COMPONENT}


def alternatives_job_name(repo: RepoRef, item: int, body_hash: str) -> str:
    """The deterministic Workflow name for the alternatives check of `item` and `body_hash`:
    `devops-cli-alternatives-<slug>-<item>-<10 hex>`, 63 characters at most (ADR 0022, #4573)."""
    return repo.unit_name(ServiceRow.ALTERNATIVES, body_hash, item)


def alternatives_job_labels(repo: RepoRef, item: int) -> dict[str, str]:
    """The ADR 0022 labels of the alternatives Workflow of `item` (#4573)."""
    return {
        COMPONENT_LABEL: ALTERNATIVES_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
        ITEM_LABEL: str(item),
    }


def alternatives_jobs_selector() -> dict[str, str]:
    """The label that selects every `roadmap-alternatives` Workflow across repositories (#4573)."""
    return {COMPONENT_LABEL: ALTERNATIVES_COMPONENT}


def alternatives_workflow_arguments(repo: RepoRef, item: int) -> dict[str, str]:
    """The parameters of WorkflowTemplate `roadmap-alternatives` for `item` (#4573)."""
    owner, name = repo.path_parts
    return {
        "repo": repo.display,
        "repository": repo.key,
        "owner": repo.owner_label,
        "name": repo.repo_label,
        "lock": f"{owner}.{name}",
        "item": str(item),
    }


def alternatives_workflow(repo: RepoRef, item: int, name: str) -> dict[str, Any]:
    """The Workflow `name` of the alternatives unit of `item` (#4573).

    Its `spec` holds only `workflowTemplateRef` and `arguments`, as ValidatingAdmissionPolicy
    `roadmap-service-workflows` requires.
    """
    arguments = alternatives_workflow_arguments(repo, item)
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {
                JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
                **alternatives_job_labels(repo, item),
            },
            "annotations": {REPOSITORY_ANNOTATION: repo.key},
        },
        "spec": {
            "workflowTemplateRef": {"name": ALTERNATIVES_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [{"name": key, "value": value} for key, value in arguments.items()]
            },
        },
    }


def refine_job_name(repo: RepoRef, item: int, body_hash: str) -> str:
    """The deterministic Workflow name for the refine unit of `item` and `body_hash`:
    `devops-cli-refine-<slug>-<item>-<10 hex>`, 63 characters at most (ADR 0022, #4568). The hash
    is of what a person wrote, so a body edit gives a new name and a write of refine does not."""
    return repo.unit_name(ServiceRow.REFINE, body_hash, item)


def refine_job_labels(repo: RepoRef, item: int) -> dict[str, str]:
    """The ADR 0022 labels of the refine Workflow of `item` (#4568)."""
    return {
        COMPONENT_LABEL: REFINE_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
        ITEM_LABEL: str(item),
    }


def refine_jobs_selector() -> dict[str, str]:
    """The label that selects every `roadmap-refine` Workflow across repositories (#4568)."""
    return {COMPONENT_LABEL: REFINE_COMPONENT}


def refine_workflow_arguments(repo: RepoRef, item: int) -> dict[str, str]:
    """The parameters of WorkflowTemplate `roadmap-refine` for `item` (#4568)."""
    owner, name = repo.path_parts
    return {
        "repo": repo.display,
        "repository": repo.key,
        "owner": repo.owner_label,
        "name": repo.repo_label,
        "lock": f"{owner}.{name}",
        "item": str(item),
    }


def refine_workflow(repo: RepoRef, item: int, name: str) -> dict[str, Any]:
    """The Workflow `name` of the refine unit of `item` (#4568).

    Its `spec` holds only `workflowTemplateRef` and `arguments`, as ValidatingAdmissionPolicy
    `roadmap-service-workflows` requires.
    """
    arguments = refine_workflow_arguments(repo, item)
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {
                JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
                **refine_job_labels(repo, item),
            },
            "annotations": {REPOSITORY_ANNOTATION: repo.key},
        },
        "spec": {
            "workflowTemplateRef": {"name": REFINE_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [{"name": key, "value": value} for key, value in arguments.items()]
            },
        },
    }


def intake_job_name(repo: RepoRef, item: int | None = None) -> str:
    """Deterministic Workflow name for batch or scoped intake (<= 63 chars, ADR 0022, #4567)."""
    key = f"item-{item}" if item is not None else "batch"
    return repo.unit_name(ServiceRow.INTAKE, key, item)


def intake_job_labels(repo: RepoRef, item: int | None = None) -> dict[str, str]:
    """ADR 0022 labels of a `roadmap-intake` Workflow (#4567)."""
    labels: dict[str, str] = {
        COMPONENT_LABEL: INTAKE_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
    }
    if item is not None:
        labels[ITEM_LABEL] = str(item)
    return labels


def intake_jobs_selector() -> dict[str, str]:
    """Label selector matching every `roadmap-intake` Workflow across repositories (#4567)."""
    return {COMPONENT_LABEL: INTAKE_COMPONENT}


def intake_workflow_arguments(repo: RepoRef, item: int | None = None) -> dict[str, str]:
    """Workflow parameters of `roadmap-intake`: `repo` (`<owner>.<name>`, casefolded) for the
    per-repository mutex, `repo_path` (`<owner>/<name>`, casefolded) for `--repo`, and `item`
    (#4567, ADR 0022)."""
    owner, name = repo.path_parts
    return {
        "repo": f"{owner}.{name}",
        "repo_path": repo.key,
        "owner": repo.owner_label,
        "name": repo.repo_label,
        "item": str(item) if item is not None else "",
    }


def intake_workflow(repo: RepoRef, name: str, *, item: int | None = None) -> dict[str, Any]:
    """Build the `roadmap-intake` Workflow `name` with only `workflowTemplateRef` and `arguments`
    (admission policy `roadmap-service-workflows`, #4567)."""
    arguments = intake_workflow_arguments(repo, item)
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {
                JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
                **intake_job_labels(repo, item),
            },
            "annotations": {REPOSITORY_ANNOTATION: repo.key},
        },
        "spec": {
            "workflowTemplateRef": {"name": INTAKE_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [{"name": key, "value": value} for key, value in arguments.items()]
            },
        },
    }


def sweep_job_name(repo: RepoRef, now: datetime, *, event: str = "", delivery: str = "") -> str:
    """Deterministic `roadmap-sweep` Workflow name for `repo`.

    With no `event`, the name is that of the 5-minute UTC tick of `now`: two wake hints in the same
    tick share one name, so the second create gets HTTP 409 and no due mark or sweep mark is
    written (#4574, ADR 0049). With an `event`, the name is that of the event and of its
    `delivery` id: a repeated delivery gets HTTP 409, and a second event in the tick has a name of
    its own (#11132). `unit_name` puts both in a hash, so the name holds no text of the delivery
    and has at most 63 characters. A delivery with no id shares the name of its tick.
    """
    utc = now.astimezone(UTC)
    bucket_minute = (utc.minute // 5) * 5
    tick = f"{utc.strftime('%Y%m%d%H')}{bucket_minute:02d}"
    return repo.unit_name(ServiceRow.SWEEP, f"{event}\0{delivery or tick}" if event else tick)


def sweep_job_labels(repo: RepoRef) -> dict[str, str]:
    """The ADR 0022 labels of the sweep Workflows for `repo` (#4574)."""
    return {
        COMPONENT_LABEL: SWEEP_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
    }


def sweep_workflow(repo: RepoRef, name: str, *, event: str = "") -> dict[str, Any]:
    """Build the `roadmap-sweep` Workflow `name` with only `workflowTemplateRef` and `arguments`
    (admission policy `roadmap-service-workflows`, #4574). `event` is a name of `SWEEP_EVENTS`, or
    empty for a sweep of the rows that are due by their interval (#11132)."""
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {
                JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
                **sweep_job_labels(repo),
                EVENT_LABEL: event,
            },
            "annotations": {REPOSITORY_ANNOTATION: repo.key},
        },
        "spec": {
            "workflowTemplateRef": {"name": SWEEP_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [
                    {"name": "repo", "value": repo.key},
                    {"name": "lock", "value": ".".join(repo.path_parts)},
                    {"name": "event", "value": event},
                ]
            },
        },
    }


def task_job_name(repo: RepoRef, item: int) -> str:
    """The deterministic Workflow name of the task unit of `item` (ADR 0022, #10748)."""
    return repo.unit_name(ServiceRow.TASK, f"item-{item}", item)


def task_job_labels(repo: RepoRef, item: int) -> dict[str, str]:
    """The ADR 0022 labels of the task Workflow of `item` (#10748)."""
    return {
        COMPONENT_LABEL: TASK_COMPONENT,
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
        OWNER_LABEL: repo.owner_label,
        REPO_LABEL: repo.repo_label,
        ITEM_LABEL: str(item),
    }


def task_workflow(repo: RepoRef, item: int, name: str) -> dict[str, Any]:
    """The Workflow `name` of the task unit of `item`, with only `workflowTemplateRef` and
    `arguments`, as admission policy `roadmap-service-workflows` requires (#10748)."""
    owner, repo_name = repo.path_parts
    arguments = {
        "repo": f"{owner}.{repo_name}",
        "repo_path": repo.key,
        "owner": repo.owner_label,
        "name": repo.repo_label,
        "item": str(item),
    }
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE, **task_job_labels(repo, item)},
            "annotations": {REPOSITORY_ANNOTATION: repo.key},
        },
        "spec": {
            "workflowTemplateRef": {"name": TASK_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [{"name": key, "value": value} for key, value in arguments.items()]
            },
        },
    }


def otel_instance_env(name: str) -> dict[str, str]:
    """The OpenTelemetry resource environment setting `service.instance.id` to `name` so each
    Job writes its own collector metric stream (#8463)."""
    return {"OTEL_RESOURCE_ATTRIBUTES": f"service.instance.id={name}"}


def stage_workflow_arguments(
    repo: RepoRef, item: int, *, deadline: datetime, branch: str, worktree: str
) -> dict[str, str]:
    """The parameters of WorkflowTemplate `roadmap-stage` for `item`: the repository as GitHub
    spells it (the one value of `--repo` and of the repository of the token), its key, its owner
    and repository labels, the casefolded `<owner>.<name>` of the mutex name (ADR 0022 section 4),
    the item, the end of the deadline of the check-out, the branch and the clone path. A parameter
    goes only into args, env values, labels, annotations and the name of the mutex of the template.
    """
    owner, name = repo.path_parts
    return {
        "repo": repo.display,
        "repository": repo.key,
        "owner": repo.owner_label,
        "name": repo.repo_label,
        "lock": f"{owner}.{name}",
        "item": str(item),
        "deadline": deadline.astimezone(UTC).isoformat(),
        "branch": branch,
        "worktree": worktree,
    }


def stage_workflow(
    repo: RepoRef,
    item: int,
    name: str,
    *,
    deadline: datetime,
    branch: str,
    worktree: str,
) -> dict[str, Any]:
    """The Workflow `name` of the stage unit of `item`. Its `spec` holds only the reference to
    WorkflowTemplate `roadmap-stage` and the arguments, as the admission policy
    `roadmap-service-workflows` allows. The labels of ADR 0022 and the annotations of the unit
    are in its metadata."""
    arguments = stage_workflow_arguments(
        repo, item, deadline=deadline, branch=branch, worktree=worktree
    )
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE, **stage_job_labels(repo, item)},
            "annotations": {
                REPOSITORY_ANNOTATION: repo.key,
                **stage_job_annotations(branch, worktree),
            },
        },
        "spec": {
            "workflowTemplateRef": {"name": STAGE_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [{"name": key, "value": value} for key, value in arguments.items()]
            },
        },
    }


def implement_workflow_arguments(
    repo: RepoRef, item: int, *, branch: str, worktree: str
) -> dict[str, str]:
    """The parameters of WorkflowTemplate `roadmap-implement` for `item` (#3105)."""
    owner, name = repo.path_parts
    return {
        "repo": repo.display,
        "repository": repo.key,
        "owner": repo.owner_label,
        "name": repo.repo_label,
        "lock": f"{owner}.{name}",
        "item": str(item),
        "branch": branch,
        "worktree": worktree,
    }


def implement_workflow(
    repo: RepoRef,
    item: int,
    name: str,
    *,
    branch: str,
    worktree: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """The Workflow `name` of the implement unit of `item` (#3105). Its `spec` holds only
    `workflowTemplateRef` (`roadmap-implement`) and `arguments`, as the admission policy
    `roadmap-service-workflows` admits."""
    arguments = implement_workflow_arguments(repo, item, branch=branch, worktree=worktree)
    moment = now or datetime.now(UTC)
    return {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Workflow",
        "metadata": {
            "name": name,
            "namespace": JOB_NAMESPACE,
            "labels": {JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE, **runner_job_labels(repo, item)},
            "annotations": {
                REPOSITORY_ANNOTATION: repo.key,
                BRANCH_ANNOTATION: branch,
                WORKTREE_ANNOTATION: worktree,
                CONST_ROADMAP_IMPLEMENT_ANNOTATION_PROGRESS_AT: str(int(moment.timestamp())),
            },
        },
        "spec": {
            "workflowTemplateRef": {"name": IMPLEMENT_WORKFLOW_TEMPLATE},
            "arguments": {
                "parameters": [{"name": key, "value": value} for key, value in arguments.items()]
            },
        },
    }


def _labelled(
    metadata: dict[str, Any] | None, extra: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """A copy of the metadata carrying the cluster-job label and the extra labels."""
    labelled = copy.deepcopy(metadata or {})
    labelled["labels"] = {
        **labelled.get("labels", {}),
        JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE,
        **(extra or {}),
    }
    return labelled


def _with_env(container: dict[str, Any], env: Mapping[str, str] | None) -> None:
    """Set the environment values on the container; a name the template sets is replaced."""
    if not env:
        return
    kept = [entry for entry in container.get("env", []) if entry.get("name") not in env]
    container["env"] = [*kept, *({"name": name, "value": value} for name, value in env.items())]


def _with_resources(
    container: dict[str, Any], resources: Mapping[str, Mapping[str, str]] | None
) -> None:
    """Replace the request and limit values that `resources` names; the other values stay."""
    if not resources:
        return
    held = container.setdefault("resources", {})
    for kind, values in resources.items():
        held[kind] = {**held.get(kind, {}), **values}


def template_container(
    pod_spec: dict[str, Any], template: JobTemplate, name: str | None = None
) -> dict[str, Any]:
    """The container `name` of `pod_spec`, an init container included, or the container that the
    template names when `name` is None. Raises ClusterJobError when the pod spec has none."""
    wanted = name or template.container
    for container in [*pod_spec.get("initContainers", []), *pod_spec["containers"]]:
        if container.get("name") == wanted:
            found: dict[str, Any] = container
            return found
    raise ClusterJobError(f"CronJob {JOB_NAMESPACE}/{template.cronjob} has no container {wanted}")


def phase_containers(pod_spec: dict[str, Any]) -> tuple[str, ...]:
    """The containers of a pod spec on the phases (#3700), in the order that they run: the init
    containers `prepare` and `agent` and the container `publish`. Empty for any other pod spec,
    such as the one-container runner template, which runs every phase in one container."""
    inits = [container.get("name") for container in pod_spec.get("initContainers", [])]
    apps = [container.get("name") for container in pod_spec["containers"]]
    if (inits, apps) != (list(_PHASE_INITS), [CONST_RUNNER_PHASE_PUBLISH]):
        return ()
    return (*_PHASE_INITS, CONST_RUNNER_PHASE_PUBLISH)


def image_digest(cronjob: dict[str, Any], template: JobTemplate) -> str | None:
    """The digest in the image of the template's container in `cronjob`: the text after the `@`,
    as `sha256:<hex>`, or None when the image names no digest. The deploy pins the digest there,
    and a Job made from `cronjob` runs it. On the phases, the container is `agent`: the
    admission policy gives the three containers one image. Raises ClusterJobError when the
    CronJob has no such container."""
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    name = CONST_RUNNER_PHASE_AGENT if phase_containers(pod_spec) else None
    image = str(template_container(pod_spec, template, name).get("image", ""))
    return image.partition("@")[2] or None


def _with_command(
    pod_spec: dict[str, Any],
    template: JobTemplate,
    args: list[str],
    env: Mapping[str, str] | None,
    resources: Mapping[str, Mapping[str, str]] | None,
) -> None:
    """Give the container of the template `args`, `env` and `resources`. On the phases (#3700),
    each container runs `args` with its own `--phase` on the run folder, all three get `env`, and
    only `agent` gets `resources`: `prepare` and `publish` keep the small row of the template."""
    phases = phase_containers(pod_spec)
    if not phases:
        container = template_container(pod_spec, template)
        container["args"] = list(args)
        _with_env(container, env)
        _with_resources(container, resources)
        return
    for phase in phases:
        container = template_container(pod_spec, template, phase)
        container["args"] = [*args, "--phase", phase, "--work", CONST_RUNNER_PHASE_RUN_DIR]
        _with_env(container, env)
    _with_resources(template_container(pod_spec, template, CONST_RUNNER_PHASE_AGENT), resources)


def _row_labels(determined_row: str | None, template: JobTemplate) -> dict[str, str]:
    """The labels of the row of a Job: the component `roadmap-<row>` of the Service lookup, the
    stack and the manager, and on a runner Job of an infra row the SSH egress label (#9286)."""
    if not determined_row:
        return {}
    row_labels = {
        COMPONENT_LABEL: f"roadmap-{determined_row}",
        PART_OF_LABEL: PART_OF_LABEL_VALUE,
        MANAGED_BY_LABEL: MANAGED_BY_LABEL_VALUE,
    }
    if template in RUNNER_TEMPLATES and determined_row in INFRA_SSH_ROWS:
        row_labels[EGRESS_LABEL] = INFRA_SSH_EGRESS
    return row_labels


def _with_infra_key(pod_spec: dict[str, Any], template: JobTemplate) -> None:
    """Add the writable `.ssh` directory and infra SSH key to a pod spec of an infra row (#9286,
    #9624): an `emptyDir` volume `ssh-dir` mounted writable at `/home/devops/.ssh`, Secret
    `infra-ssh-key` with mode 0400 (optional) mounted read-only as `subPath: id_ed25519` at
    `/home/devops/.ssh/id_ed25519` in `agent`, and the path of the key file in
    `ANSIBLE_SSH_PRIVATE_KEY_FILE` on `agent`. `prepare` and `publish` hold the App key, so neither
    mounts them."""
    pod_spec.setdefault("volumes", []).extend(
        [
            {"name": INFRA_SSH_DIR_VOLUME, "emptyDir": {}},
            {
                "name": INFRA_SSH_VOLUME,
                "secret": {"secretName": INFRA_SSH_SECRET, "defaultMode": 0o400, "optional": True},
            },
        ]
    )
    agent = template_container(pod_spec, template, CONST_RUNNER_PHASE_AGENT)
    agent.setdefault("volumeMounts", []).extend(
        [
            {"name": INFRA_SSH_DIR_VOLUME, "mountPath": INFRA_SSH_MOUNT_PATH},
            {
                "name": INFRA_SSH_VOLUME,
                "mountPath": INFRA_SSH_KEY_FILE,
                "subPath": INFRA_SSH_KEY_NAME,
                "readOnly": True,
            },
        ]
    )
    _with_env(agent, {INFRA_SSH_KEY_VARIABLE: INFRA_SSH_KEY_FILE})


def _with_infra_cluster_access(pod_spec: dict[str, Any], template: JobTemplate) -> None:
    """Grant the `agent` container of an `infra-apply` Job scoped Kubernetes API access (#9618):
    switch the pod to ServiceAccount `devops-cli-infra-apply` (keeping
    `automountServiceAccountToken: false`), add the projected 3600-second token volume
    `infra-token` and kubeconfig ConfigMap volume `kubeconfig`, and mount both read-only with
    `KUBECONFIG` on `agent` only. `prepare` and `publish` hold the GitHub App key and never mount
    either volume."""
    pod_spec["serviceAccountName"] = INFRA_APPLY_SERVICE_ACCOUNT
    pod_spec.setdefault("volumes", []).extend(
        [
            {
                "name": INFRA_TOKEN_VOLUME,
                "projected": {
                    "sources": [
                        {
                            "serviceAccountToken": {
                                "path": "token",
                                "expirationSeconds": INFRA_TOKEN_EXPIRATION_SECONDS,
                            }
                        },
                        {
                            "configMap": {
                                "name": INFRA_CA_CONFIGMAP,
                                "items": [{"key": "ca.crt", "path": "ca.crt"}],
                            }
                        },
                    ]
                },
            },
            {
                "name": INFRA_KUBECONFIG_VOLUME,
                "configMap": {"name": INFRA_KUBECONFIG_CONFIGMAP},
            },
        ]
    )
    agent = template_container(pod_spec, template, CONST_RUNNER_PHASE_AGENT)
    agent.setdefault("volumeMounts", []).extend(
        [
            {
                "name": INFRA_TOKEN_VOLUME,
                "mountPath": INFRA_TOKEN_MOUNT_PATH,
                "readOnly": True,
            },
            {
                "name": INFRA_KUBECONFIG_VOLUME,
                "mountPath": INFRA_KUBECONFIG_MOUNT_PATH,
                "readOnly": True,
            },
        ]
    )
    _with_env(agent, {INFRA_KUBECONFIG_VARIABLE: INFRA_KUBECONFIG_FILE})


def _with_infra_access(
    pod_spec: dict[str, Any], template: JobTemplate, determined_row: str | None
) -> None:
    """Attach infra-row SSH access (`infra-plan`, `infra-apply`) and cluster API access
    (`infra-apply` only) when `template` is the runner template (#9286, #9618)."""
    if template not in RUNNER_TEMPLATES or determined_row not in INFRA_SSH_ROWS:
        return
    _with_infra_key(pod_spec, template)
    if determined_row == ServiceRow.INFRA_APPLY:
        _with_infra_cluster_access(pod_spec, template)


def _with_brain_private_rules(
    pod_spec: dict[str, Any], template: JobTemplate, private_rules_path: Path | None
) -> None:
    """Project ConfigMap `brain-private-rules` in volume `config` of a runner Job when
    `roadmap.brain.private_rules_path` is set (#10892). Volume `config` already mounts read-only
    at `/config` in each container, so each key of the ConfigMap appears at `/config/<key>`. A scan
    Job keeps the two sources of its template. Raises ClusterJobError when `template` is the
    runner template and volume `config` is absent or not projected, so a template change cannot
    drop the private rules in silence."""
    if template not in RUNNER_TEMPLATES or private_rules_path is None:
        return
    volume = next((v for v in pod_spec.get("volumes", []) if v.get("name") == "config"), None)
    projected = (volume or {}).get("projected")
    sources = projected.get("sources") if isinstance(projected, dict) else None
    if not isinstance(sources, list):
        raise ClusterJobError(
            f"CronJob {JOB_NAMESPACE}/{template.cronjob} has no projected volume config for the "
            f"brain private rules at {private_rules_path}"
        )
    if not any(
        (source.get("configMap") or {}).get("name") == BRAIN_PRIVATE_RULES_CONFIGMAP
        for source in sources
        if isinstance(source, dict)
    ):
        sources.append({"configMap": {"name": BRAIN_PRIVATE_RULES_CONFIGMAP}})


def build_job(
    cronjob: dict[str, Any],
    args: list[str],
    name: str,
    *,
    template: JobTemplate = DEFAULT_TEMPLATE,
    env: Mapping[str, str] | None = None,
    labels: Mapping[str, str] | None = None,
    deadline: int | None = None,
    annotations: Mapping[str, str] | None = None,
    resources: Mapping[str, Mapping[str, str]] | None = None,
    repo: RepoRef | str | None = None,
    item: int | None = None,
    row: ServiceRow | str | None = None,
    suspend: bool = False,
    private_rules_path: Path | None = None,
) -> dict[str, Any]:
    """The Job the CronJob's template makes, with only args, name, labels, `env`, the deadline,
    the annotations, the `resources` and the suspension changed.

    The labels go on the Job and on its pods, so `-l app.kubernetes.io/name=devops-cli-job`
    finds both. With `repo`, the owner, repo and repository annotations are set on the Job and its
    pod, as are the component and stack labels. The implement Job of the runner template also
    gets the label `implement-repo`, and a Job of another row does not. `deadline` replaces the
    `activeDeadlineSeconds` of the template. `resources` maps `requests` and `limits` to the
    values that replace those of the container, such as `{"requests": {"memory": "2Gi"}}`.
    `suspend` creates the Job suspended: the Job controller starts no pod until a patch resumes it.
    `private_rules_path` adds ConfigMap `brain-private-rules` to volume `config` of a runner Job
    (#10892).
    """
    job_template = cronjob["spec"]["jobTemplate"]
    spec = copy.deepcopy(job_template["spec"])
    pod_template = spec["template"]

    extra_labels: dict[str, str] = {}
    extra_annotations: dict[str, str] = {}

    determined_row = row or (ServiceRow.IMPLEMENT.value if template in RUNNER_TEMPLATES else None)
    if repo is not None:
        repo_ref = repo if isinstance(repo, RepoRef) else RepoRef(repo)
        extra_labels[OWNER_LABEL] = repo_ref.owner_label
        extra_labels[REPO_LABEL] = repo_ref.repo_label
        if item is not None:
            extra_labels[ITEM_LABEL] = str(item)
        if template in RUNNER_TEMPLATES and determined_row == ServiceRow.IMPLEMENT.value:
            extra_labels[CONST_ROADMAP_IMPLEMENT_JOB_LABEL] = repo_ref.id
        extra_annotations[REPOSITORY_ANNOTATION] = repo_ref.key

    extra_labels.update(_row_labels(determined_row, template))

    merged_labels = {**extra_labels, **(labels or {})}
    if template == PLANNER_TEMPLATE:
        merged_labels.setdefault(JOB_NAME_LABEL, PLANNER_NAME_LABEL_VALUE)
    merged_annotations = {**extra_annotations, **(annotations or {})}

    pod_template["metadata"] = _labelled(pod_template.get("metadata"), merged_labels)
    if merged_annotations:
        pod_template["metadata"]["annotations"] = {
            **pod_template["metadata"].get("annotations", {}),
            **merged_annotations,
        }

    _with_command(pod_template["spec"], template, args, env, resources)
    _with_infra_access(pod_template["spec"], template, determined_row)
    _with_brain_private_rules(pod_template["spec"], template, private_rules_path)

    metadata = _labelled(job_template.get("metadata"), merged_labels)
    metadata.update(name=name, namespace=JOB_NAMESPACE)
    if merged_annotations:
        metadata["annotations"] = {**metadata.get("annotations", {}), **merged_annotations}

    if deadline is not None:
        spec["activeDeadlineSeconds"] = deadline
    if suspend:
        spec["suspend"] = True
    return {"apiVersion": "batch/v1", "kind": "Job", "metadata": metadata, "spec": spec}


def scan_job_name(pull: int, head: str) -> str:
    """Deterministic review scan Job name `devops-cli-scan-<pull>-<head12>` (<= 63 chars)."""
    name = f"devops-cli-scan-{pull}-{head.lower()[:12]}"
    return name[:63].rstrip("-")


def build_scan_job(
    cronjob: dict[str, Any],
    *,
    repo: RepoRef | str,
    pull: int,
    head: str,
    base: str,
    worktree_rel: str,
    name: str | None = None,
) -> dict[str, Any]:
    """Build a review scan Job from `PLANNER_TEMPLATE` (`devops-cli-scan-run`, ADR 0076, #8730).

    The pod mounts claim `roadmap-service-home` read-only at `/repo` and runs
    `devops review branch --repo /repo/<worktree_rel> --base <base> --static-scan-only` with no
    component label (required by ValidatingAdmissionPolicy `roadmap-service-jobs`).
    """
    clean_rel = worktree_rel.lstrip("/")
    args = [
        "review",
        "branch",
        "--repo",
        f"/repo/{clean_rel}",
        "--base",
        base,
        "--static-scan-only",
    ]
    return build_job(
        cronjob,
        args,
        name or scan_job_name(pull, head),
        template=PLANNER_TEMPLATE,
        repo=repo,
        annotations={UNIT_KEY_ANNOTATION: f"{pull}:{head}"},
    )
