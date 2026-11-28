# Proposal: #3655

## Why
The repository has no Grafana dashboard for roadmap pipeline outcomes: plans per day, time in a phase, implement success by class, repair rounds, and tokens per delivered item. Four Service implement metrics from `#3069` also remain deferred from the `Roadmap Service` row of `roadmap-service-telemetry.json`. Alert rules were split to `#6039` and `#5919`.

## What Changes
- Create `k8s/devops/dashboards/roadmap-pipeline.json` with panels for plans per day (`devops_cli_roadmap_stage_total{result="staged"}`), time in a phase (`devops_cli_roadmap_item_age_seconds` via `last_over_time` over at least `1h`), implement success by class (`devops_cli_service_implement_jobs_total`), repair rounds (`devops_cli_service_implement_repair_rounds_total`), and tokens per delivered item (`devops_cli_service_implement_tokens_total` / succeeded jobs), filtered by `$job` and `$repo`.
- Provision `roadmap-pipeline.json` in `k8s/devops/dashboards/kustomization.yaml` under `grafana-devops-cli-dashboards`.
- Add `src/devops_cli/grafana/pipeline_dashboard.py` with validation checks for declared metrics, required pipeline panels, `job`/`repo` variable filtering, and `last_over_time` gauge reads, wired into `tests/grafana/test_grafana_dashboards.py`, `tests/telemetry/test_telemetry_instruments.py`, and `tests/gate/k8s_checks/dashboards.py`.
- Chart the four deferred implement counters (`devops_cli_service_implement_jobs_total`, `devops_cli_service_implement_repair_rounds_total`, `devops_cli_service_implement_tokens_total`, `devops_cli_service_implement_consecutive_failures`) in the `Roadmap Service` row of `k8s/devops/dashboards/roadmap-service-telemetry.json`, and empty `deferred_metrics` in `tests/grafana/test_grafana_dashboards.py`.
- Add promtool fixture cases in `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` (and the new Service row panels in `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`) evaluated by `tests/prometheus/test_dashboard_queries.py`.

## Capabilities
- `roadmap-pipeline-dashboard`: Provisions `roadmap-pipeline.json` and validates its metrics, panels, variables, gauge queries, and promtool evaluation.
- `roadmap-service-telemetry-dashboard`: Charts all four deferred `#3069` Service implement metrics in the `Roadmap Service` row and removes `deferred_metrics`.

## Impact
- `k8s/devops/dashboards/roadmap-pipeline.json` (new)
- `k8s/devops/dashboards/kustomization.yaml`
- `k8s/devops/dashboards/roadmap-service-telemetry.json`
- `src/devops_cli/grafana/pipeline_dashboard.py` (new)
- `tests/grafana/test_grafana_dashboards.py`
- `tests/telemetry/test_telemetry_instruments.py`
- `tests/gate/k8s_checks/dashboards.py`
- `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` (new)
- `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`

## Feasibility
Confirmed against the codebase: `ROADMAP_STAGE_TOTAL` (`instruments.py:379`), `ROADMAP_ITEM_AGE` (`instruments.py:513`), and all four `CONST_SERVICE_METRIC_IMPLEMENT_*` constants (`constants.py:1882-1903`, `counter_series.py:106-130`, `consecutive_failures.py:58-89`) already exist. `tests/gate/k8s_checks/dashboards.py` and `tests/prometheus/test_dashboard_queries.py` provide provisioning and promtool evaluation gates.

## Existing Tool Considered
Grafana (`grafana/grafana`, AGPL-3.0, in use) provisions product dashboards from `k8s/devops/dashboards/` via ConfigMap `grafana-devops-cli-dashboards`, and `promtool` evaluates PromQL fixtures in `tests/prometheus/test_dashboard_queries.py`. Only the dashboard JSON, PromQL validation helpers, and fixture test cases are added.
