# argo-workflow-templates Delta Specification

## ADDED Requirements

### Requirement: Argo lint hook checks k8s/devops Argo objects
The `.pre-commit-config.yaml` configuration SHALL define the `argo-lint` hook (`stages: [pre-push, manual]`, `files: ^k8s/devops/`, `pass_filenames: false`) running `argo lint --offline` across the `WorkflowTemplate` and `CronWorkflow` manifests of `k8s/devops` in one invocation.

#### Scenario: Hook passes on repository Argo objects
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` runs
- **THEN** it exits 0 and reports no lint error

#### Scenario: Hook fails on singular schedule key in a scratch CronWorkflow
- **WHEN** a scratch copy replaces `schedules` with `schedule` in a CronWorkflow under `k8s/devops` and `argo lint --offline` runs
- **THEN** `argo lint --offline` exits non-zero reporting the invalid singular key

### Requirement: Admission policy enforces WorkflowTemplate deadline, pod GC, and TTL
`k8s/devops/admissionpolicy-workflowtemplate.yaml` SHALL define `ValidatingAdmissionPolicy` and `ValidatingAdmissionPolicyBinding` `workflowtemplate-required-fields` using standard CEL for namespace `devops` to reject CREATE or UPDATE of a `WorkflowTemplate` lacking `spec.activeDeadlineSeconds`, `spec.podGC.strategy`, or `spec.ttlStrategy`, and SHALL be listed in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]`.

#### Scenario: Kustomize render, kubeconform, kube-linter, and deploy-stack dry run include the policy
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` and `make lint` run
- **THEN** `deploy-stack` lists `admissionpolicy-workflowtemplate.yaml` and `kubeconform` and `kube-linter` exit 0
