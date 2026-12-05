# Proposal: #4747

## Why
Panels 2, 3, 4, 5, 10, 11, and panel 18's forks target in `k8s/devops/dashboards/project-metrics.json` read stale Prometheus gauges from periodic Service snapshots:
- `devops_cli_project_releases` stops at the 10-release snapshot limit.
- `devops_cli_project_release_interval_days` rounds intervals to 0.1 days and drops intervals under 72 minutes.
- `devops_cli_project_ci_runs` labels workflow runs with dynamic run names and grows unbounded cardinality.
- `devops_cli_project_forks` reads a periodic snapshot instead of the GitHub API count.

At the same time, the Service metrics row fetches `/actions/runs` and `/milestones` only to build those snapshots, while `grafana/github-datasource` is provisioned in `dan-petty/homelab#278` under uid `grafana-github-datasource`.

## What Changes
- Switch panels 2, 3, 4, and 5 of `k8s/devops/dashboards/project-metrics.json` to `queryType: "Releases"` on `grafana-github-datasource`.
- Switch panels 10 and 11 and the `workflow` variable to `Workflow_Runs` and `Workflows` on `grafana-github-datasource`, bounded by panel `timeFrom: "7d"`.
- Switch panel 18's forks target to `queryType: "Repositories"` on `grafana-github-datasource`, while keeping `devops_cli_project_stars` (deferring total current stars to `#8627`).
- Add hidden `owner` and `repository` query variables derived from `$repo`.
- Extend `Target` (`query_type`, `options`) and `Panel` (`time_from`) in `src/devops_cli/grafana/schema.py`, add `CONST_GRAFANA_GITHUB_DATASOURCE_TYPE`, and teach `src/devops_cli/grafana/linter.py` to require `queryType` and enforce `timeFrom` <= 7d on `Workflow_Runs` targets.
- Remove `PROJECT_RELEASES`, `PROJECT_CI_RUNS`, `PROJECT_RELEASE_INTERVAL_DAYS`, and `PROJECT_FORKS` from `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/github/metrics.py`, `docs/TELEMETRY.md`, `openspec/specs/project-metrics-dashboard/spec.md`, and `tests/fixtures/dashboard_queries/project-metrics.yaml`.
- Add `workflow_runs: bool = True` and `milestones: bool = True` to `collect_project_metrics_report` and pass both as `False` in `_run_metrics_adapter` (`src/devops_cli/roadmap/run.py`), while `devops gh metrics` keeps both tables.

## Capabilities
- `project-metrics-dashboard`: Panels 2, 3, 4, 5, 10, 11, and panel 18 forks query `grafana-github-datasource`; four replaced project gauges leave code, dashboards, specs, docs, and fixtures; `_run_metrics_adapter` skips workflow run and milestone reads.
- `grafana-dashboard-lint`: `devops grafana dashboards lint` validates `grafana-github-datasource` `queryType` and rejects `Workflow_Runs` targets without a `timeFrom` <= 7d.

## Impact
- `k8s/devops/dashboards/project-metrics.json`
- `src/devops_cli/config/constants.py`
- `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`
- `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/github/metrics.py`, `src/devops_cli/roadmap/run.py`
- `docs/TELEMETRY.md`
- `tests/fixtures/dashboard_queries/project-metrics.yaml`
- `tests/grafana/test_grafana_dashboards.py`, `tests/github/test_github_metrics.py`, `tests/roadmap/test_roadmap_run_metrics.py`, `tests/telemetry/test_telemetry_instruments.py`

## Feasibility
- Confirmed all four deprecated metrics exist in `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/github/metrics.py`, `k8s/devops/dashboards/project-metrics.json`, `docs/TELEMETRY.md`, `openspec/specs/project-metrics-dashboard/spec.md`, and `tests/fixtures/dashboard_queries/project-metrics.yaml`.
- Confirmed `dan-petty/homelab` provisions `grafana-github-datasource@2.11.0` with type `grafana-github-datasource`, uid `grafana-github-datasource`, and GitHub App auth (`k8s/monitoring/grafana-values.yaml`).
- Verified upstream `grafana/github-datasource` v2.11.0 `pkg/models/workflows.go`, `pkg/github/releases.go`, `pkg/github/repositories.go`, and `pkg/github/workflows.go` field names and query schema.

## Existing Tool Considered
- `grafana/github-datasource` (Apache-2.0, maintained): already provisioned in the cluster under `grafana-github-datasource`. It answers `Releases`, `Workflows`, `Workflow_Runs`, and `Repositories` queries directly from GitHub with App authentication and 5-minute caching. No new dependency or custom exporter is built.
