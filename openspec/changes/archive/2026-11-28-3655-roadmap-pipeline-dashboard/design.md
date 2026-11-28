# Design: #3655

## Context
Product dashboards live in `k8s/devops/dashboards/` and build into ConfigMap `grafana-devops-cli-dashboards` (`grafana_dashboard: "1"`). `tests/gate/tree_checks/config_values.py` caps the number of tests in `tests/grafana/test_grafana_dashboards.py` and `tests/telemetry/test_telemetry_instruments.py` that read `k8s/` files, while `tests/gate/k8s_checks/dashboards.py` runs checks over `k8s/devops/dashboards/` under `devops ci --check --only k8s`.

## Goals
- Provide a concise `roadmap-pipeline.json` (<400 lines) with the 5 pipeline outcome panels filtered by `job=~"$job"` and `repo=~"$repo"`.
- Validate declared metrics, required pipeline panels, variable filtering, and `last_over_time` gauge reads through pure functions in `src/devops_cli/grafana/pipeline_dashboard.py` so both `tests/grafana/test_grafana_dashboards.py` (committed lint test + synthetic error-path tests without increasing `config_reads.toml`) and `tests/gate/k8s_checks/dashboards.py` execute them.
- Chart the 4 deferred `#3069` counters in the `Roadmap Service` row of `roadmap-service-telemetry.json` and empty `deferred_metrics`.
- Verify every new query in `promtool` via `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` and `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.

## Decisions
1. Place validation logic in `src/devops_cli/grafana/pipeline_dashboard.py` checking:
   - every `devops_cli_*` series in a query belongs to `INSTRUMENTS` or `CONST_SERVICE_METRIC_*`, raising/returning messages containing the offending query;
   - `roadmap-pipeline.json` defines panels for `devops_cli_roadmap_stage_total` (with `result="staged"`), `devops_cli_roadmap_item_age_seconds`, `devops_cli_service_implement_jobs_total`, `devops_cli_service_implement_repair_rounds_total`, and `devops_cli_service_implement_tokens_total`, reporting any missing panel by name;
   - every panel query filters `$job`, and queries grouping by `repo` or matching repository series filter `$repo`, reporting the panel title and missing variable;
   - snapshot gauge queries wrap `devops_cli_roadmap_item_age_seconds` (and `devops_cli_service_implement_consecutive_failures`) in `last_over_time(...[<range>])` with window >= `1h`, reporting the panel title and bare query.
2. In `roadmap-service-telemetry.json`, insert the 4 deferred `Roadmap Service` panels at `y=57` (`h=8`, `w=6` each across columns 0..24) and shift downstream rows (`Alternatives Check` and `Roadmap Job Success`) down by `8` grid rows so no panels overlap.
