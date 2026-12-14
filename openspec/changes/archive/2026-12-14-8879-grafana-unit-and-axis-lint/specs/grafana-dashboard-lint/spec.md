## ADDED Requirements

### Requirement: Panel unit ids follow CONST_GRAFANA_UNIT_IDS
On non-upstream dashboards, `devops grafana dashboards lint` SHALL reject any non-empty default or override `unit` outside `CONST_GRAFANA_UNIT_IDS` across all panel types.

#### Scenario: Disallowed default or override unit fails lint
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k unit_id_rule` lints a `barchart` with default unit `percent` and a `timeseries` with override unit `ms`
- **THEN** each produces one unit error naming the panel and unit, while `percentunit` passes and upstream dashboards are skipped

### Requirement: Value axis titles end with a unit in parentheses
On non-upstream dashboards, `devops grafana dashboards lint` SHALL reject any `timeseries` or `barchart` panel whose `axisPlacement` is not `hidden` when `fieldConfig.defaults.custom.axisLabel` is empty or does not end with a unit in parentheses.

#### Scenario: Missing or unitless axis title fails lint
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k axis_title_rule` lints panels with missing, plain, parenthesized, and hidden value axes
- **THEN** missing and plain axis titles fail, parenthesized and hidden value axes pass, and upstream dashboards are skipped
