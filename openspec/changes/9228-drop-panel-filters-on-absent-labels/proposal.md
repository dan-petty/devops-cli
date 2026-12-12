# Proposal: #9228

## Why

Four product dashboard panels filter on a `repo` label that their metric does not carry, so they show no data: panels 22 and 23 of `devops-project-metrics` select `devops_cli_upstream_service_status` with `repo`, and panels 46 and 61 of `roadmap-service-telemetry` select `devops_cli_service_webhook_deliveries_total` with `repo`. The static dashboard lint and the promtool fixtures do not find the defect: the lint compares metric names only, and the fixture gives the upstream status series a `repo` label that the emitter never writes. A live label check is needed so the next such panel is refused before it reaches Grafana.

## What Changes

- Remove `repo="$repo"` from the expressions of panels 22 and 23 of `k8s/devops/dashboards/project-metrics.json`. The upstream provider status is global, so no repository filter applies.
- Remove `repo=~"$repo"` from the `devops_cli_service_webhook_deliveries_total` selectors of panels 46 and 61 of `k8s/devops/dashboards/roadmap-service-telemetry.json`. Keep the `repo` matcher on the `devops_cli_service_jobs_total` selectors of the same panels.
- Change the first test group of `tests/fixtures/dashboard_queries/project-metrics.yaml` to input series, expressions and variables with no `repo` label, and add cases for the changed webhook panels to `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml` whose input series carry `provider`, `event` and `outcome`.
- Add `positive_labels` to `SeriesSelector` in `src/devops_cli/prometheus/promql.py`: the label names of the `=` and `=~` matchers of one selector, without the label name of a `!=` or `!~` matcher.
- Add `label_names(selector, *, start)` to `PrometheusClient` in `src/devops_cli/prometheus/client.py`: one `GET /api/v1/labels` with `match[]` set to the selector and `start` set to the start time.
- Add `--live` and `--dry-run` to `devops grafana dashboards lint`, and change its dry-run class from `no-external-request` to `request-plan`. For each `devops_cli_` metric of a Prometheus target, it reads the label names that Prometheus returns for the metric over 7 days, and reports each `=` or `=~` matcher on a label name that the response does not hold. The finding names the dashboard, the panel, the metric and the label. A metric with no series in the window gives no finding. The rule lives in `src/devops_cli/grafana/linter.py`, and the option in `src/devops_cli/commands/grafana.py`.
- The option reads `prometheus.url`. When it is not set, the command exits 1 with `Prometheus URL not configured. Run: devops config set prometheus.url <url>`. Without `--live`, the command sends no request. Under `--dry-run` with `--live`, the command sends no request and prints the `GET /api/v1/labels` request that a real run would send for each distinct `devops_cli_` metric.
- State the live label rule in the Dashboards section of `k8s/README.md`, and regenerate `docs/commands/grafana.md` with `uv run devops docs generate` for the new options. The generator does not change `docs/CLI_REFERENCE.md`, which holds one row for the group `devops grafana dashboards` and no row or option of `dashboards lint`.
- The change deletes no code. A new option, a new finding and a changed panel query are behavior that a consumer observes, so the change carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None. The panel changes extend the capabilities that own the two dashboards, and the live rule extends the capability that owns the dashboard lint.

### Modified Capabilities

- `project-metrics-dashboard`: a new requirement holds that panels 22 and 23 select `devops_cli_upstream_service_status` on `job` and `service` only, with no `repo` matcher.
- `roadmap-service-telemetry-dashboard`: a new requirement holds that panels 46 and 61 select `devops_cli_service_webhook_deliveries_total` with no `repo` matcher and keep the `repo` matcher on `devops_cli_service_jobs_total`.
- `grafana-dashboard-lint`: new requirements hold the live label rule, its no-request, dry-run plan and missing-URL cases, and the selector and client data it reads; the requirement "Dashboard rules documentation" is extended to name the live rule.
- `command-dry-run-class`: the requirement `grafana-request-plans` adds `grafana dashboards lint` to its commands, and the requirement `grafana-no-external-request` is removed, because the command now sends reads under `--live` and so carries the class `request-plan`.

## Impact

- `k8s/devops/dashboards/project-metrics.json`, `k8s/devops/dashboards/roadmap-service-telemetry.json`, `tests/fixtures/dashboard_queries/project-metrics.yaml`, `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml`.
- `src/devops_cli/prometheus/promql.py`, `src/devops_cli/prometheus/client.py`, `src/devops_cli/prometheus/prometheus_plans.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/commands/grafana.py`, `src/devops_cli/commands/prometheus.py`, `src/devops_cli/lang/en/help.py`.
- `tests/prometheus/test_promql_analysis.py`, `tests/prometheus/test_prometheus_client.py`, `tests/grafana/test_dashboards_live_label.py`, `tests/grafana/test_grafana_dashboards.py`, `tests/commands/test_telemetry_monitoring_dry_run.py`.
- `k8s/README.md`, and `docs/commands/grafana.md` from `uv run devops docs generate`.
- No dependency, no manifest and no service change.

## Feasibility

Confirmed in this checkout on 2026-12-12:

- `rg -n -F 'devops_cli_upstream_service_status{job=\"$job\",repo=\"$repo\"' k8s/devops/dashboards` finds exactly 2 selectors, at `k8s/devops/dashboards/project-metrics.json:1662` and `:1761`, in panels 22 and 23. `rg -n 'webhook_deliveries_total.*repo=~' k8s/devops/dashboards` finds 4 expressions in 2 panels, at `k8s/devops/dashboards/roadmap-service-telemetry.json:149` (panel 61 target B) and `:1146`, `:1155`, `:1164` (panel 46 targets A, B and C). The 4 expressions hold 10 selectors of `devops_cli_service_webhook_deliveries_total` (3, 2, 3 and 2), and each of the 10 has the matcher `repo=~"$repo"`.
- `src/devops_cli/telemetry/service_status.py:123` calls `emit(UPSTREAM_SERVICE_STATUS, ..., {"service": service})`, so the upstream status metric carries `service` and the resource label `job`, and no `repo`.
- `src/devops_cli/server/routes/webhooks.py:546-549` counts a delivery with the labels `provider`, `event` and `outcome`, and `_delivery_label_sets` (`:849-860`) gives those three keys. The metric carries no `repo`. The `repo` of lines 552-558 is a field of the log record, not a label of the counter.
- The first test group of `tests/fixtures/dashboard_queries/project-metrics.yaml` gives its input series `repo="dan-petty/devops-cli"` (`:10-21`), a label that the emitter never writes.
- `check_dashboard_series` (`src/devops_cli/k8s/check.py:67-85`) compares only the `devops_cli_` metric names of a dashboard with the names that the product sends. It reads no label.
- `devops grafana dashboards lint` (`src/devops_cli/commands/grafana.py:404-455`) calls `lint_dashboard_files` and opens no HTTP client, so the lint is static.
- The count of 4 affected panels is the issue's live scan of 2026-12-09. This checkout has no live Prometheus, so the count is unverified here. The census command is `uv run devops grafana dashboards lint --live k8s/devops/dashboards` after the rule is built; it must name panels 22, 23, 46 and 61 and no other. The plan decides each named member: panels 22 and 23 are removed, and panels 46 and 61 are restricted to the webhook selectors. A finding on another panel is a new member that the implementer decides as removed, restricted or allowlisted with a reason, or names a follow-up issue.

## Existing Tool Considered

pint (`https://github.com/cloudflare/pint`, Apache-2.0, maintained) is the tool of the `alternatives` block of the issue body, which gives `Alternatives check of 2026-12-12: in-use.` The repository runs pint offline over the alert rules file (`pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml`, `.pre-commit-config.yaml:329-336`), so that run queries no server and reads no dashboard JSON. pint therefore covers the rule-file check but not the panel fix or the live dashboard lint.

The change builds the live label rule into the existing Grafana linter instead, and this is its written cost: about 80 lines with tests, about 1 hour and 150,000 tokens of agent work to build, keep and fix. The rule reuses the existing dashboard discovery, the existing Prometheus client and the existing finding format. No internal code is deleted.
