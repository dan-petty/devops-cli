# Spec Delta

## ADDED Requirements

### Requirement: The panel schema reads the noValue text

The panel schema of `src/devops_cli/grafana/schema.py` SHALL read `fieldConfig.defaults.noValue` as the optional string field `no_value`, so that the lint reads the text that a panel shows when its query returns no series.

#### Scenario: A dashboard panel holds a noValue text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k no_value_field` loads a dashboard whose stat panel holds `"fieldConfig": {"defaults": {"noValue": "0"}}`
- **THEN** the `field_config.defaults.no_value` of the panel is `"0"`, and a panel without the key gives `None`

### Requirement: The lint reports a stat or bar counter panel with no noValue

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report a warning when a `stat`, `barchart` or `bargauge` panel has a target that applies `increase()` or `rate()` to a metric name that ends in `_total` and its `fieldConfig.defaults.noValue` is unset or empty. The warning SHALL name the panel and `noValue`. A panel of that kind with a `noValue` SHALL give no warning.

#### Scenario: A counter stat panel without a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_without_no_value` runs the command `devops grafana dashboards lint tests/fixtures/dashboards/counter_without_no_value/`
- **THEN** the command exits 0 and prints a warning that names the panel `Commands in the range` and `noValue`

#### Scenario: A counter stat panel with a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_with_no_value` lints the payload of that fixture with `"noValue": "0"` added to the defaults of its panel
- **THEN** the report holds no warning

### Requirement: The lint reports a table counter panel without the no-events text

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report a warning when a `table` panel has a target that applies `increase()` or `rate()` to a metric name that ends in `_total` and its `fieldConfig.defaults.noValue` is not `No events in range`. The warning SHALL name the panel and `No events in range`.

#### Scenario: A counter table panel without the no-events text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_table_without_no_value` runs the command `devops grafana dashboards lint tests/fixtures/dashboards/counter_table_without_no_value/`
- **THEN** the command exits 0 and prints a warning that names the panel `Commands in the range` and `No events in range`

### Requirement: The lint reports a blocked panel that does not name its issue

`src/devops_cli/grafana/linter.py` SHALL hold the table `_BLOCKED_PANEL_ISSUES` that maps a metric name to the open issue that blocks it. For a dashboard that is not an upstream copy, the lint SHALL warn when a target selects a metric of that table and the panel description lacks the issue text. The warning SHALL name the panel and the issue. `_BLOCKED_PANEL_LABELS` SHALL limit a metric to selectors that match on one label.

#### Scenario: The table names the issue of each blocked metric

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_issues` reads `_BLOCKED_PANEL_ISSUES`
- **THEN** it holds 7 entries: `dan-petty/homelab#293` for the six `devops_cli:job_*` recording rules, and `#9228` for `devops_cli_upstream_service_status`

#### Scenario: A blocked panel without its issue in the description

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_without_issue` runs the command `devops grafana dashboards lint tests/fixtures/dashboards/blocked_panel_without_issue/`
- **THEN** the command exits 0 and prints a warning that names the panel `GitHub published service status` and `#9228`

#### Scenario: A panel that reads the status metric with no repo matcher

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k upstream_status_without_repo_matcher` lints the payload of that fixture with the matcher `repo="example"` removed from the query
- **THEN** the lint gives no warning, because the series exists and #9228 does not block the panel (`_BLOCKED_PANEL_LABELS` maps `devops_cli_upstream_service_status` to `repo`)

### Requirement: Each counter panel states its empty case

Each panel of the seven dashboards that the change names SHALL set `fieldConfig.defaults.noValue` to `0` when it shows a count, to a text that names the missing measurement when it shows a share, and to `No events in range` when it shows a table or a time series. A panel that `dan-petty/homelab#293` or `#9228` blocks SHALL name that issue in its description instead.

#### Scenario: The counter panels of the seven dashboards

- **WHEN** `grep -c '"noValue"' k8s/devops/dashboards/*.json` runs
- **THEN** the counts are `ai-spend.json` 9, `devops-ai-rag.json` 10, `devops-cli.json` 5, `project-brain.json` 3, `roadmap-pipeline.json` 6, `roadmap-service-telemetry.json` 15 and `project-metrics.json` 0, which sums to 48

### Requirement: The seven dashboards pass every empty-case rule

The seven dashboards under `k8s/devops/dashboards/` SHALL pass `devops grafana dashboards lint` with zero errors and zero warnings.

#### Scenario: Lint the product dashboards

- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** the command exits 0 and prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).`
