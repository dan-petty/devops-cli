# Tasks: Hold Metric Series to a Measured Budget (#8023)

## 1. Service counter cardinality and `_created` suppression

- [x] 1.1 Remove `size_bucket` and `item_class` from `devops_cli_service_implement_failures_total` in `src/devops_cli/roadmap/implement/implement_submit.py` and `src/devops_cli/server/counter_series.py`.
- [x] 1.2 Call `prometheus_client.disable_created_metrics()` in `src/devops_cli/server/service.py` at Service start.
- [x] 1.3 Add unit tests in `tests/server/test_counter_series.py` and update `tests/roadmap/stage/test_roadmap_stage_size.py`.

## 2. Alerting, docs, and ADR 0021 Status History

- [x] 2.1 Add `DevopsCliMetricSeriesOverBudget` to `k8s/devops/monitoring/prometheus-rules-values.yaml`, add `scrape_samples_scraped` to `SERVED_SERIES`, add promtool fixture `tests/fixtures/prometheus_rules/devops_cli_metric_series_over_budget.yaml`, and add the Alerting table row in `k8s/README.md`.
- [x] 2.2 Document the five measured series budget values (`2026-12-06`, #8023) and updated failures counter labels in `src/devops_cli/docs/generator.py` and regenerate `docs/TELEMETRY.md`.
- [x] 2.3 Append two dated Status History lines to ADR 0021 and add doc/ADR assertions in `tests/docs/test_docs.py`.
