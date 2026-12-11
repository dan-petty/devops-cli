# Proposal: Chart Pending Workflows on the Service dashboard (#8375)

## Why

The `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` charts Service lane queue depth via `devops_cli_service_queue_depth`, but shows no count of Argo Workflows waiting in phase `Pending` for a mutex or semaphore.

## What Changes

- Add timeseries panel `Queue: pending workflows` to `k8s/devops/dashboards/roadmap-service-telemetry.json` reading `sum(argo_workflows_gauge{phase="Pending"})` with unit `short`, noting in its description that the gauge includes every Pending workflow of the controller.
- Keep existing panel `Queue: queue depth by lane` unchanged.
- Add promtool test coverage in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.

## Existing Tool Considered

Argo Workflows controller already exposes `argo_workflows_gauge{phase=...}` to Prometheus. No new exporter or metric series is added.

## Impact

- Affected files: `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`
