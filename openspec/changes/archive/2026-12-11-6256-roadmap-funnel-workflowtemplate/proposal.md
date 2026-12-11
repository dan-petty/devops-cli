# Proposal: #6256

## Why

`devops roadmap eval funnel` is delivered in the tree and in released images (`#5494`, `#7084`), but no cluster manifest runs it as the GitHub App with egress to Loki on TCP 3100 (`roadmap-implement` Jobs cannot reach Loki).

## What Changes

- Add `k8s/devops/workflowtemplate-roadmap-funnel.yaml` (`WorkflowTemplate` `roadmap-funnel`, component `roadmap-funnel`, `serviceAccountName: devops-cli`, `envFrom` `devops-cli`, `activeDeadlineSeconds: 1800`, `ttlStrategy`, `podGC`, `since` and `repo` parameters) running `devops roadmap eval funnel --since <since> --repo <repo> --json`.
- Add `k8s/devops/networkpolicy-roadmap-funnel.yaml` admitting egress from `app.kubernetes.io/component: roadmap-funnel` to namespace `logging` on TCP 3100.
- List both manifests in `k8s/devops/kustomization.yaml`.

## Capabilities

- `argo-workflow-templates`: Add `roadmap-funnel` WorkflowTemplate and its Loki egress NetworkPolicy.

## Impact

- `k8s/devops/workflowtemplate-roadmap-funnel.yaml`, `k8s/devops/networkpolicy-roadmap-funnel.yaml`, `k8s/devops/kustomization.yaml`, `openspec/specs/argo-workflow-templates/spec.md`.

## Feasibility

Modeled directly on `k8s/devops/workflowtemplate-grade-check.yaml` and `k8s/devops/networkpolicy-grade-check.yaml`; complies with `k8s/devops/admissionpolicy-workflowtemplate.yaml`.

## Existing Tool Considered

Uses the repository's existing `devops roadmap eval funnel` command (`src/devops_cli/roadmap/job_funnel.py`) and Argo Workflows `WorkflowTemplate`; no application code is built.
