## MODIFIED Requirements

### Requirement: Primed label sets and created series suppression
The Service SHALL prime at most 2,000 label sets for each primed counter across 9 repositories, SHALL prime no counter that a row pod counts, and SHALL call `prometheus_client.disable_created_metrics()` at start so `/metrics` exports no `_created` series.

#### Scenario: Service metrics stay within budget and omit created series
- **WHEN** `prime_service_counters` runs for 9 repositories and the Service serves `/metrics`
- **THEN** every primed counter holds at most 2,000 label sets, `/metrics` holds no series of `devops_cli_service_implement_failures_total`, and `/metrics` contains no `_created` lines

## ADDED Requirements

### Requirement: The row series of a sweep pod stay inside the series budget
A sweep pod that counts one success of each row of `SWEEP_ROWS` for 9 repositories, one stage Job, one fix-checks Job and one delivered implement Job SHALL add at most 150 series of the 11 row pod instruments.

#### Scenario: A sweep of 9 repositories
- **WHEN** `uv run pytest tests/telemetry/test_row_pod_series.py -k series_budget` counts these results in a process with `KUBERNETES_SERVICE_HOST`
- **THEN** the OTLP export holds 149 series of the 11 names
