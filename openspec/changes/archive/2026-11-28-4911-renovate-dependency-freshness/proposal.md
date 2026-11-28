# Proposal: #4911

## Why
No metric shows how far behind pinned dependencies are across repositories and managers. `devops ci outdated` reads only direct Python dependencies and prints a CI log, and its scheduled run in `.github/workflows/ci.yml` was routinely cancelled. Self-hosted Renovate now runs in `dan-petty/homelab` (#6684) and writes its JSON file report (`reportType: "file"`), so a local-or-scheduled CLI command can export four OTLP gauges and populate a Grafana panel.

## What Changes
- Add `devops ci freshness --report <path>` (`src/devops_cli/commands/ci.py` and `src/devops_cli/ci/renovate.py`) to parse a Renovate JSON file report and emit four OTLP gauges via `emit()`: `devops_cli_dependencies_outdated`, `devops_cli_dependencies_tracked`, `devops_cli_dependencies_libyears`, and `devops_cli_dependency_update_oldest_pending_seconds`.
- Declare the four gauge instruments in `src/devops_cli/telemetry/instruments.py` with their series bounds and regenerate `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md`, and `docs/commands/ci.md`.
- Add a Grafana panel to `k8s/devops/dashboards/devops-cli.json` and a PromQL fixture case in `tests/fixtures/dashboard_queries/devops-cli.yaml` querying `sum by (repository, manager) (last_over_time(devops_cli_dependencies_outdated{job=~"$job"}[$__range]))`.
- Remove the log-only `Dependency Freshness` job from `.github/workflows/ci.yml`, update its `schedule` comment and ADR 0014, and keep `devops ci outdated` available for local use.

## Capabilities
- `ci-freshness`: Parse Renovate JSON file reports, emit the four dependency-freshness OTLP gauges, display outdated dependencies in `devops-cli.json`, and remove the legacy CI freshness job.

## Impact
- `src/devops_cli/ci/renovate.py`, `src/devops_cli/commands/ci.py`, `src/devops_cli/ci/ci_plans.py` (if CI plans hold `freshness`), `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/lang/en/help.py`.
- `k8s/devops/dashboards/devops-cli.json`, `tests/fixtures/dashboard_queries/devops-cli.yaml`.
- `.github/workflows/ci.yml`, `docs/adr/0014-required-checks-gate-the-merge-and-the-pre-push-hook-runs-the-fast-static-checks.md`, `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md`, `docs/commands/ci.md`.

## Feasibility
Confirmed against source: `src/devops_cli/commands/ci.py:2575` holds `outdated`; `.github/workflows/ci.yml:13,756` holds the schedule comment and `dependency-freshness` job; `docs/adr/0014-required-checks-gate-the-merge-and-the-pre-push-hook-runs-the-fast-static-checks.md:43` names it; `src/devops_cli/telemetry/instruments.py` declares all `INSTRUMENTS` and `emit()`; and `k8s/devops/dashboards/devops-cli.json` (UID `devops-cli-telemetry`, ending at panel `id: 25`, `y: 58`) is linted by `devops grafana dashboards lint k8s/devops/dashboards` and tested by `tests/telemetry/test_telemetry_instruments.py` and `tests/prometheus/test_dashboard_queries.py`.

## Existing Tool Considered
`raffis/renovate-metrics` (Apache-2.0) exports per-dependency series from Renovate debug JSON logs to a Prometheus Pushgateway, lacking aggregated manager `libYears`, oldest pending age, OTLP output, and file report reading. Building the Renovate file report parser, four OTLP gauges, panel, and tests reuses the existing OTLP exporter at lower complexity (about 150 lines of source and 150 lines of tests, ~200k tokens).
