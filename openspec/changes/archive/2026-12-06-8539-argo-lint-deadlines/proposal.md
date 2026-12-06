# Proposal: #8539

## Why
Since #8041 removed the legacy `devops ci` check, no hook runs `argo lint --offline` over `k8s/devops` Argo objects, `k8s/README.md` still references the removed `devops ci` check, and no admission policy enforces `activeDeadlineSeconds`, `podGC`, and `ttlStrategy` on `WorkflowTemplate` resources in namespace `devops` (ADR 0052).

## What Changes
- Add the `argo-lint` pre-commit hook (`stages: [pre-push, manual]`, `files: ^k8s/devops/`, `pass_filenames: false`) running `argo lint --offline` across all `WorkflowTemplate` and `CronWorkflow` files in `k8s/devops`.
- Add `k8s/devops/admissionpolicy-workflowtemplate.yaml` defining `ValidatingAdmissionPolicy` and `ValidatingAdmissionPolicyBinding` `workflowtemplate-required-fields` for `CREATE`/`UPDATE` on `WorkflowTemplate` objects in namespace `devops`, and register it in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]`.
- Update `k8s/README.md`, `src/devops_cli/roadmap/runner_tools.py`, and ADR 0052 `Status History`.

## Capabilities
- `argo-workflow-templates`: Enforce offline `argo lint` hook and admission policy requiring `activeDeadlineSeconds`, `podGC`, and `ttlStrategy` on `WorkflowTemplate` manifests in `k8s/devops`.

## Impact
`.pre-commit-config.yaml`, `k8s/devops/admissionpolicy-workflowtemplate.yaml`, `k8s/devops/kustomization.yaml`, `src/devops_cli/commands/k8s/stack_lifecycle.py`, `src/devops_cli/roadmap/runner_tools.py`, `k8s/README.md`, `docs/adr/0052-argo-workflows-is-the-engine-of-the-roadmap-jobs.md`.

## Feasibility
Confirmed `/usr/local/bin/argo` (`v4.1.7`) passes `argo lint --offline` cleanly on all `k8s/devops/workflowtemplate-*.yaml` and `cronworkflow-*.yaml` files, and all 9 WorkflowTemplates already declare `activeDeadlineSeconds`, `podGC`, and `ttlStrategy`.

## Existing Tool Considered
Argo Workflows (`argo lint --offline`, verdict `in-use`) and built-in Kubernetes `ValidatingAdmissionPolicy` + `ValidatingAdmissionPolicyBinding` with standard CEL expressions (`kubernetes/kubernetes`, matching `k8s/devops/roadmap-service/admissionpolicy.yaml`), requiring no extra controller, CRD, or custom Python linter.
