# Proposal: #4743

## Why
The dashboard linter (`src/devops_cli/grafana/linter.py`) currently checks only identity, panel ids, grid layout, datasources, and PromQL syntax, allowing dashboards to ship `$__range` on non-instant graph panels, fixed `rate`/`increase` windows, `or vector(0)` fallbacks, unbounded high-cardinality labels, `histogram_count` on seconds axes, and defects hidden inside collapsed rows.

## What Changes
- Add the five dashboard lint rules and recursive collapsed-row panel inspection (`panel_count` and checks) to `src/devops_cli/grafana/linter.py` and `schema.py`, plus `CONST_GRAFANA_UNBOUNDED_LABELS` in `src/devops_cli/config/constants.py`.
- Fix existing violations across `k8s/devops/dashboards/` (`ai-spend.json`, `devops-cli.json`, `project-metrics.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`) with zero exemptions.
- Update `src/devops_cli/grafana/service_dashboard.py` to write burn-rate recording rules to `<uid>-rules.yaml` and query those rules in `_burn_chart`.
- Document the five rules and ten unbounded labels in `k8s/README.md`, and add unit and promtool tests.

## Capabilities
- `grafana-dashboard-lint`: enforce all five query/panel lint rules and collapsed-row inspection with zero exemptions on product dashboards.
- `service-dashboard-template`: write burn-rate recording rules to `<uid>-rules.yaml` and query them from `_burn_chart`.

## Impact
- `src/devops_cli/config/constants.py`, `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/grafana/service_dashboard.py`
- `k8s/devops/dashboards/{ai-spend,devops-cli,project-metrics,roadmap-pipeline,roadmap-service-telemetry}.json`, `k8s/README.md`
- `tests/grafana/test_grafana_dashboards.py`, `tests/grafana/test_service_dashboard.py`, `tests/prometheus/test_dashboard_queries.py`, `tests/fixtures/dashboard_queries/{devops-cli,project-metrics,roadmap-pipeline,roadmap-service-telemetry,service-template}.yaml`

## Feasibility
Verified against `src/devops_cli/grafana/{linter,schema,service_dashboard}.py`, `k8s/devops/dashboards/*.json`, and `tests/prometheus/test_dashboard_queries.py`. Environment monitoring dashboards moved to `dan-petty/homelab` (#277) and `environment_freeze.py` is removed, so only product dashboards remain here.

## Existing Tool Considered
Alternatives check recorded `not-applicable`. Issue body notes `grafana/dashboard-linter` v0.4.0 covers only `rate()` without `$__rate_interval` and lacks custom rules for `$__range`, `increase` windows, legends, units, and `or vector(0)`.
