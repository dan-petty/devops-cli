## MODIFIED Requirements

### Requirement: Range variable rule
The linter SHALL report an error when a `timeseries`, `graph` or `barchart` Prometheus target uses `$__range` and is not instant, except in a range window that `@ end()` or `@ start()` pins to one end of the query range.

#### Scenario: Range variable in a graph target
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k range_variable` runs on a fixture dashboard whose `timeseries` Prometheus target uses `$__range` and is not instant
- **THEN** the test passes and the report names the dashboard uid, the panel title and the target refId, and the same target with `$__rate_interval` gives no issue

#### Scenario: A window pinned to the end of the range
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k pinned_to_its_end` runs on a fixture time series whose target ranks its entities with `sum_over_time((x)[$__range:$__interval] @ end())`
- **THEN** the report holds no range variable error
