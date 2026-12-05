# Proposal: #5159

## Why

The `docs-audit` and `pages-health` roadmap steps have no Argo Workflows schedule for `service.repos`, no default-branch push subscription to trigger `docs-audit` when docs change, no `--json` output on `devops config get` for `withParam`, no `ServiceRow.DOCS_AUDIT`, no `configmap.yaml` mode defaults, and no `devops_cli_docs_findings_total` counter.

## What Changes

- Add WorkflowTemplate `k8s/devops/workflowtemplate-roadmap-docs.yaml` and CronWorkflows `k8s/devops/cronworkflow-roadmap-pages-health.yaml` (daily) and `k8s/devops/cronworkflow-roadmap-docs-audit.yaml` (weekly), registering them in `k8s/devops/kustomization.yaml` and `PRODUCT_POST_HELM_BY_STACK["devops"]`.
- Add `roadmap.docs_audit.mode: plan` and `roadmap.pages_health.mode: plan` to `k8s/devops/configmap.yaml`.
- Add `--json` option to `devops config get` printing compact JSON (`["octo/a","octo/b"]`) for `withParam`.
- Add `ServiceRow.DOCS_AUDIT`, its permissions in `ROW_TOKEN_PERMISSIONS`, shared `DOCS_AUDIT_GLOBS` and `launch_docs_audit` in `docs_audit.py`, `"push"` in `CONST_ROADMAP_WEBHOOK_EVENTS`, and default-branch docs push routing in `webhooks.py`.
- Declare `DOCS_FINDINGS_TOTAL` (`devops_cli_docs_findings_total` with `repo`, `row`, `check`, `action`) in `instruments.py` and emit it in `reconcile_finding_issues`.
- Document the schedules and router subscription in `k8s/README.md`, `docs/ROUTINE_TASKS.md`, and generated CLI/telemetry docs.

## Capabilities

- `docs-audit-schedule`: Scheduled and push-triggered `docs-audit` and `pages-health` Workflows with repository fan-out, ConfigMap modes, and finding reconciliation metrics.

## Impact

- Each Service repository runs `pages-health` daily and `docs-audit` weekly under `roadmap-docs` in `plan` mode until switched to `on`, plus push-triggered `docs-audit` runner Jobs on docs changes.

## Feasibility

Verified against `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `src/devops_cli/server/routes/webhooks.py`, `src/devops_cli/roadmap/finding_issues.py`, `src/devops_cli/commands/config.py`, `src/devops_cli/github/app_installation.py`, and `k8s/devops/configmap.yaml`. Note that `configmap.yaml` holds the committed ConfigMap (renamed from `configmap.example.yaml`).

## Existing Tool Considered

Argo Workflows (`in-use`, ADR 0008) handles the CronWorkflow schedules and `withParam` WorkflowTemplate fan-out; GitHub webhooks and Prometheus telemetry use existing repo infrastructure.
