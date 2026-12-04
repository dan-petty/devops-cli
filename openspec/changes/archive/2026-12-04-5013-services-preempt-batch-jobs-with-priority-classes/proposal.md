# Proposal: #5013

## Why

A pending service pod cannot preempt a runner Job after a node loss when both run at default priority `0`. Adding ordered `PriorityClass` objects lets `platform` and `service` pods preempt `batch` workloads, and stops batch Jobs from preempting other pods.

## What Changes

- Add three `PriorityClass` manifests under `k8s/devops/priorityclasses.yaml` (`platform` at `1000000`, `service` at `100000`, and `batch` at `-10` with `preemptionPolicy: Never`) with sync-wave `-1` and include them in `k8s/devops/kustomization.yaml`.
- Update `ValidatingAdmissionPolicy` `roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml` to require `priorityClassName: batch` on governed Service Jobs.
- Set `priorityClassName: batch` on `cronjob-runner.yaml`, `cronjob-stage.yaml`, and `roadmap-service/cronjob-planner-run.yaml`.
- Set `podPriorityClassName: batch` on `workflowtemplate-rag-ingest.yaml` and `priorityClassName: service` on `roadmap-service/deployment.yaml`.
- Update `docs/CLUSTER.md` and add tests in `tests/k8s/test_k8s_priority_classes.py`.

## Capabilities

### Modified Capabilities

- `roadmap-implement-runner`: Replace the ban on `priorityClassName` in `roadmap-service-jobs` with mandatory `priorityClassName: batch`, add `platform`/`service`/`batch` `PriorityClass` manifests in `k8s/devops/`, and assign classes on `k8s/devops/` workloads (`dan-petty/homelab#291` covers platform and stack workloads).

## Impact

- Kubernetes manifests in `k8s/devops/` and `k8s/devops/roadmap-service/`.
- `docs/CLUSTER.md` and `openspec/specs/roadmap-implement-runner/spec.md`.
- `tests/k8s/test_k8s_priority_classes.py`.

## Feasibility

Verified in the repository: `k8s/devops/` holds no `PriorityClass` manifests today, `k8s/devops/roadmap-service/admissionpolicy.yaml` line 290 forbids `priorityClassName`, and the five target workload manifests set no priority class. `#3064` is closed (`COMPLETED`); `#4719` was closed `NOT_PLANNED`; `#8041` removed `tests/gate/k8s_checks/job_admission_policy.py` in favor of `kube-linter`, `kubeconform`, and plain unit tests.

## Existing Tool Considered

Kubernetes `PriorityClass` (`scheduling.k8s.io/v1`, built-in) plus `kube-linter`, `kubeconform`, and `ValidatingAdmissionPolicy` CEL rules. No custom scheduler or controller is built.
