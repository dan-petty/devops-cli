# Design

## Decisions
- Run `argo lint --offline` across all `k8s/devops/workflowtemplate-*.yaml` and `k8s/devops/cronworkflow-*.yaml` files in one invocation via `sh -c` so `workflowTemplateRef` references resolve across files and `RUNNER_TOOLS` tracks `hook:argo-lint` under `sh`.
- Place both `ValidatingAdmissionPolicy` and `ValidatingAdmissionPolicyBinding` named `workflowtemplate-required-fields` in `k8s/devops/admissionpolicy-workflowtemplate.yaml`, matching the `roadmap-service/admissionpolicy.yaml` pattern and scoped to namespace `devops` via `namespaceSelector`.
- Register `admissionpolicy-workflowtemplate.yaml` in `PRODUCT_MANIFESTS_BY_STACK["devops"]` so `deploy-stack` applies it before post-Helm WorkflowTemplates.

## Rejected alternatives
- Per-file `argo lint --offline`: fails to resolve `workflowTemplateRef` across files.
- Kyverno / OPA Gatekeeper / controller `workflowDefaults`: adds extra controllers or moves environment-invariant safety checks out of the product base.
- Pytest test inspecting YAML files: disallowed for manifests per `docs/TESTING.md`.
