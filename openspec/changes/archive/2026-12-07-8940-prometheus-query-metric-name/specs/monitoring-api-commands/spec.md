## ADDED Requirements

### Requirement: Prometheus query outputs preserve the metric name and support serialization formats
`devops prometheus query` and `devops prometheus query-range` SHALL render series using `PrometheusSeries.series_str` (`<metric>{k="v"}`, `<metric>`, `{k="v"}`, or `{}`) in text/table output (with column `Series` in `query`), keep `label_str` unchanged for LogQL callers, and accept `--format` (`table`, `json`, `yaml`) and `--json` emitting `query`, `status`, and `series` with full `labels` including `__name__`.

#### Scenario: Instant and range queries show metric names and serialize to JSON
- **WHEN** `tests/models/test_prometheus_models.py` and `tests/commands/test_prometheus.py` invoke `series_str`, `devops prometheus query`, and `devops prometheus query-range` with `--format table` or `--format json` / `--json`
- **THEN** table/range text displays `__name__` instead of `(no labels)` and JSON output includes `series[0].labels.__name__` alongside values
