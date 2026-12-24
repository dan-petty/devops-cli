# telemetry-series-budget Specification

## Purpose

Measured metric series budgets for short pods, CLI processes, and `roadmap-service`, counter cardinality limits, `_created` series suppression, and the `DevopsCliMetricSeriesOverBudget` Prometheus alert (#8023).

## Requirements

### Requirement: Telemetry series budget
`docs/TELEMETRY.md` SHALL state the five measured metric series budget values (100 cluster-monitoring / 150 OTLP per short pod, 300,000 new series/day for short pods, 10 OTLP series median per CLI process, 8,000 exported series per `roadmap-service` pod, and 2,000 primed label sets per counter for 9 repositories) with the `2026-12-06` (#8023) measurement as source.

#### Scenario: Docs generator writes the series budget
- **WHEN** `devops docs generate` builds `docs/TELEMETRY.md`
- **THEN** the page states all five budget values and the `2026-12-06` source date

### Requirement: Primed label sets and created series suppression
The Service SHALL prime at most 2,000 label sets for each primed counter across 9 repositories, SHALL prime no counter that a row pod counts, and SHALL call `prometheus_client.disable_created_metrics()` at start so `/metrics` exports no `_created` series.

#### Scenario: Service metrics stay within budget and omit created series
- **WHEN** `prime_service_counters` runs for 9 repositories and the Service serves `/metrics`
- **THEN** every primed counter holds at most 2,000 label sets, `/metrics` holds no series of `devops_cli_service_implement_failures_total`, and `/metrics` contains no `_created` lines

### Requirement: Alert on a Service pod above the series budget
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL define `DevopsCliMetricSeriesOverBudget` firing after 30 minutes when `max(scrape_samples_scraped{job="roadmap-service"}) > 8000` with severity `warning`, tested by promtool and listed in the Alerting table of `k8s/README.md`.

#### Scenario: Promtool verifies over-budget firing and under-budget silence
- **WHEN** `promtool test rules` runs `tests/fixtures/prometheus_rules/devops_cli_metric_series_over_budget.yaml`
- **THEN** the alert fires after 30 minutes at 8,001 samples and stays quiet at 7,000 samples

### Requirement: The row series of a sweep pod stay inside the series budget
A sweep pod that counts one success of each row of `SWEEP_ROWS` for 9 repositories, one stage Job, one fix-checks Job and one delivered implement Job SHALL add at most 150 series of the 11 row pod instruments.

#### Scenario: A sweep of 9 repositories
- **WHEN** `uv run pytest tests/telemetry/test_row_pod_series.py -k series_budget` counts these results in a process with `KUBERNETES_SERVICE_HOST`
- **THEN** the OTLP export holds 149 series of the 11 names
