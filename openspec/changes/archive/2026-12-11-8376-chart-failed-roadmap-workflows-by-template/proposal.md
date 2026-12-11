# Proposal: Chart failed roadmap Workflows by template (#8376)

## Why

Roadmap rows running as Argo Workflows (`roadmap-brain`, `roadmap-docs`, `roadmap-resolve`, `roadmap-split`, and future `roadmap-*` templates) can fail or be killed without emitting a `devops_cli_service_jobs_total` error sample. No dashboard panel shows failed roadmap workflows by template.

## What Changes

- Add bar gauge panel `Errors: failed roadmap workflows by WorkflowTemplate in the range` at `gridPos` `(x=18, y=33, w=6, h=8)` in `k8s/devops/dashboards/roadmap-service-telemetry.json` reading `sum by (name) (increase(argo_workflows_workflowtemplate_triggered_total{name=~"roadmap-.+",phase=~"Error|Failed"}[$__range])) > 0`, sorted descending by value.
- Add promtool test coverage in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- Update living spec `openspec/specs/roadmap-service-telemetry-dashboard/spec.md` for the three roadmap workflow telemetry panels (#8374, #8375, #8376).

## Existing Tool Considered

Argo Workflows controller already exposes `argo_workflows_workflowtemplate_triggered_total` with `name` and `phase` labels. No custom Argo metric or exporter is added.

## Impact

- Affected files: `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`, `openspec/specs/roadmap-service-telemetry-dashboard/spec.md`
