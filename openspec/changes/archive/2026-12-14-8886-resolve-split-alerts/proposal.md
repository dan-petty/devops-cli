# Proposal: Alert on failed or useless resolve and split runs (#8886)

## Why

`RoadmapResolveNoSuccess` read `devops_cli_service_jobs_total{row="resolve"}`, which CLI runs in CronWorkflow `roadmap-resolve` never emit, and `roadmap-split` had neither a no-success alert nor a useful-share alert.

## What Changes

- Base `RoadmapResolveNoSuccess` (8h) and new `RoadmapSplitNoSuccess` (12h) in `k8s/devops/monitoring/prometheus-rules-values.yaml` on `argo_workflows_workflowtemplate_triggered_total`.
- Add `RoadmapResolveUsefulShareLow` and `RoadmapSplitUsefulShareLow` (< 0.5 over 14d with >= 20 marked items) using `devops_cli_roadmap_row_useful_total`.
- Update `Steward row runs by result` (panel id 10) in `k8s/devops/dashboards/roadmap-pipeline.json` and `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` to read `argo_workflows_workflowtemplate_triggered_total{name=~"roadmap-resolve|roadmap-split"}`.
- Update `tests/fixtures/prometheus_rules/roadmap_stewards_tests.yaml`, `k8s/README.md`, and `openspec/specs/roadmap-pipeline-dashboard/spec.md`.
