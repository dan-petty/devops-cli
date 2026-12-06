# Design

## Decisions
- Align `openspec/specs/project-metrics-dashboard/spec.md` to `k8s/devops/dashboards/project-metrics.json` (the deployed dashboard) using `MODIFIED Requirements` deltas in OpenSpec.
- Add `check_dashboard_spec_sync` and tests in `tests/docs/test_project_metrics_dashboard_spec.py` to fail whenever a panel title or concrete `last_over_time` query in the spec is absent from `project-metrics.json`, or when `[$__range]` returns in gauge panel specs.

## Rejected alternatives
- Changing `k8s/devops/dashboards/project-metrics.json` to match stale spec names: unnecessary churn to deployed panels when the dashboard queries are the intended behavior.
- Updating prose without adding a check: leaves spec-to-dashboard drift undetected on future edits.
