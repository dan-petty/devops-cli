# Proposal: #3105

## Why
The implement row of the roadmap Service ran each item as a single Kubernetes `batch/v1` Job copied from CronJob `devops-cli-runner`. That pattern coupled step execution into one pod, retried the whole pod on transient exit 75 failures, and depended on Job-specific admission rules instead of the Argo Workflows pattern established by ADR 0049, ADR 0052, and `#6594` (`roadmap-stage`).

## What Changes
- Add WorkflowTemplate `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) with three ordered step pods (`prepare`, `agent`, `publish`), per-step exit-75 retries (`limit: "3"`, `30s` backoff factor `2`), a shared PVC (`volumeClaimTemplates`, `volumeClaimGC: OnWorkflowCompletion`), strict secret separation (`devops-jobs-llm-key` only on `agent`), mutex `item-<owner>.<name>-<n>`, and semaphore `agent`.
- Register `workflowtemplate-roadmap-implement.yaml` in `k8s/devops/kustomization.yaml` and `tests/k8s/test_devops_jobs_llm_key.py`.
- Grant `patch` on `argoproj.io/workflows` to Role `roadmap-service-jobs` (`k8s/devops/roadmap-service/role.yaml`) and add `UPDATE` rules to ValidatingAdmissionPolicy `roadmap-service-workflows` (`k8s/devops/roadmap-service/admissionpolicy-workflows.yaml`) allowing only `spec.activeDeadlineSeconds` (1 to 14400), `spec.shutdown: Terminate`, and progress/stall annotations.
- Update `cluster_job.py`, `cluster_job_api.py`, `implement_submit.py`, `implement_deadline.py`, and `job_probe.py` to submit, probe, monitor, extend, and terminate implement Argo Workflows while continuing to read legacy `batch/v1` Jobs during rollout.
- Update `docs/CLUSTER.md`, `k8s/README.md`, and unit tests.

## Capabilities
- `roadmap-implement-job/runner-job`
- `roadmap-implement-job/deadline`

## Impact
- Implement runs now execute as Argo Workflows under `roadmap-implement` with per-step pod isolation and per-step exit-75 retry.
- CronJob `devops-cli-runner` stays in place for the other runner rows (`fix-checks`, `fix-conflict`, `review`, `docs-audit`, `infra-plan`, `infra-apply`).

## Feasibility
- Confirmed `workflowtemplate-stage.yaml`, `admissionpolicy-workflows.yaml`, `cluster_job.py`, `cluster_job_api.py`, `implement_submit.py`, `implement_deadline.py`, and `job_probe.py` against `origin/main`.
- Verified `kubeconform`, `kube-linter`, `argo-lint`, `celpy` CEL evaluation, and pytest suites pass.

## Existing Tool Considered
Argo Workflows (`argoproj.io/v1alpha1`, already installed in the cluster and adopted by ADR 0049 and ADR 0052) covers step ordering, per-step retries, PVC garbage collection, item mutexes, and agent semaphores. No new tool or library is added.
