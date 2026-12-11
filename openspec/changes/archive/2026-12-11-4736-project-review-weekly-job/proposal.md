# Proposal: Run the project review for each complete ISO week

## Why

No scheduled job runs `devops roadmap review` for complete ISO weeks or handles on-demand version reviews in Argo Workflows. Weekly reviews must run automatically for every repository in `service.repos`, recover deleted index entries, respect job limit caps (ADR 0048), and allow on-demand version range runs with `-p window=A..B`.

## What Changes

- Add `roadmap.project_review.due_limit` (default `3`) and `roadmap.project_review.review_timeout_seconds` (default `480`) settings under `RoadmapProjectReviewConfig`.
- Add `src/devops_cli/roadmap/project_review/due.py` and the `devops roadmap review due` subcommand to select due complete ISO weeks oldest first (from the older of 30 days ago and the oldest index entry, capped per run), clone each target repository with full history and tags, and run `devops roadmap review run ... --publish --replace` (or run an on-demand version window via `--window A..B --repo OWNER/NAME`).
- Add Argo Workflows manifests `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/cronworkflow-project-review.yaml`, and `k8s/devops/networkpolicy-project-review.yaml`, and register them in `k8s/devops/kustomization.yaml`.
- Update `docs/roadmap/jobs.md`, `docs/CLUSTER.md`, and generated CLI docs (`docs/CLI_REFERENCE.md`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/commands/roadmap.md`).

## Capabilities

### Modified Capabilities
- `roadmap-project-review`: Add due ISO-week selection, capped due execution (`devops roadmap review due --run`), on-demand version window routing, and the `project-review` Argo WorkflowTemplate, CronWorkflow, and NetworkPolicy.

## Impact

- Affected code: `src/devops_cli/config/defaults.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/config/settings.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/roadmap/project_review/due.py`, `src/devops_cli/commands/roadmap_review.py`.
- Affected manifests & docs: `k8s/devops/workflowtemplate-project-review.yaml`, `k8s/devops/cronworkflow-project-review.yaml`, `k8s/devops/networkpolicy-project-review.yaml`, `k8s/devops/kustomization.yaml`, `docs/roadmap/jobs.md`, `docs/CLUSTER.md`, generated docs.
