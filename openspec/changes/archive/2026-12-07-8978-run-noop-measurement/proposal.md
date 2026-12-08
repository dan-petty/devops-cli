# Proposal: #8978

## Why
No recorded run of the `devops-cli-noop` measurement (#4566) existed, `k8s/README.md` still sent results to closed issue #4566, and both `k8s/README.md` and `k8s/devops/workflowtemplate-devops-cli-noop.yaml` still named `repo=devops-cli` and `item-<repo>-<n>` instead of the ADR 0022 `<owner>.<name>` mutex key.

## What Changes
- Run all five `devops-cli-noop` measurement scenarios against live Argo Workflows controller `v4.1.7` (`templateReferencing: Strict`) in namespace `devops`, clean up all temporary `WorkflowTemplate` copies, post the Workflow names/times/image/results on #8978, and verify them with a second agent.
- Update `k8s/README.md` (Argo Workflows, Measurement) with one command per measurement scenario, the five recorded results (`2026-12-07`, `v4.1.7`), and `item-<owner>.<name>-<n>` mutex naming without `#4566` comment references.
- Update the parameter comment in `k8s/devops/workflowtemplate-devops-cli-noop.yaml` to `item-<owner>.<name>-<n>`, update `argo-workflow-templates` spec scenario text accordingly, and post result links on #6594, #4567, and #3105.

## Capabilities
- `argo-workflow-templates`: Update the measurement scenario in `openspec/specs/argo-workflow-templates/spec.md` to record results in `k8s/README.md` instead of a comment on closed #4566.

## Impact
Documents verified Argo Workflows v4.1.7 behavior (HTTP `401 Unauthorized` without a token, mutex wait excluded from `activeDeadlineSeconds`, queue preservation across controller rollout restart, and creation-time `--from` parameter binding under `Strict`) for #6594, #4567, and #3105.

## Feasibility
Confirmed live cluster access (`kubectl`, `argo v4.1.7`, `WorkflowTemplate/devops-cli-noop` in namespace `devops`, `argo-workflows-workflow-controller` in namespace `argo-workflows`) and open state of #6594, #4567, and #3105 via `devops gh issue view`.

## Existing Tool Considered
Used the installed `argo` CLI and `kubectl` against the live cluster; no custom code or dependency was built (~40k tokens, ~20 minutes).
