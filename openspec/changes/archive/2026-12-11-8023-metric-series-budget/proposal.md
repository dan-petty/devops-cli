# Proposal: Hold Metric Series to a Measured Budget (#8023)

## Why

A read-only cluster measurement on `2026-12-06` showed each `roadmap-service` pod exporting 30,235 metric series, with 23,760 of those coming from zero-primed label sets and `_created` series of `devops_cli_service_implement_failures_total` (11,880 sets across `class`, `repo`, `size_bucket`, and `item_class`) and 3,061 additional `_created` series across other counters. No alert, dashboard, or catalog query groups `devops_cli_service_implement_failures_total` by `size_bucket` or `item_class`, and no code reads `_created` series. ADR 0021 also called for a metric series budget that did not yet exist in `docs/TELEMETRY.md`.

## What Changes

- Document the five measured metric series budget values (`2026-12-06`, #8023) and updated counter labels in `docs/TELEMETRY.md` via `src/devops_cli/docs/generator.py`.
- Remove `size_bucket` and `item_class` from `devops_cli_service_implement_failures_total` at emit (`src/devops_cli/roadmap/implement/implement_submit.py`) and prime (`src/devops_cli/server/counter_series.py`), keeping `class` and `repo` (216 label sets for 9 repositories).
- Call `prometheus_client.disable_created_metrics()` at Service startup (`src/devops_cli/server/service.py`) so `/metrics` exports no `_created` lines.
- Add unit tests asserting the 216-set failures counter prime, the <= 2,000-set per-counter budget for 9 repositories, and zero `_created` lines on `/metrics`.
- Add alert `DevopsCliMetricSeriesOverBudget` (`max(scrape_samples_scraped{job="roadmap-service"}) > 8000` for `30m`, severity `warning`) to `k8s/devops/monitoring/prometheus-rules-values.yaml`, register `scrape_samples_scraped` in `SERVED_SERIES`, add promtool fixture `tests/fixtures/prometheus_rules/devops_cli_metric_series_over_budget.yaml`, and add a row to the Alerting table of `k8s/README.md`.
- Append two dated Status History lines to ADR 0021 without editing its body.

## Existing Tool Considered

`prometheus_client` (already in use) provides `disable_created_metrics()` and counter labeling; no external tool measures or enforces a repository metric series budget, so unit tests and a Prometheus alert cover the gap.
