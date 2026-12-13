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

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_without_no_value` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/counter_without_no_value/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold one warning whose `panel` is `Commands in the range` and whose `message` holds `noValue`

#### Scenario: A counter stat panel with a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_with_no_value` lints the payload of that fixture with `"noValue": "0"` added to the defaults of its panel
- **THEN** the report holds no warning

### Requirement: The lint reports a table counter panel without the no-events text

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report a warning when a `table` panel has a target that applies `increase()` or `rate()` to a metric name that ends in `_total` and its `fieldConfig.defaults.noValue` is not `No events in range`. The warning SHALL name the panel and `No events in range`.

#### Scenario: A counter table panel without the no-events text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_table_without_no_value` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/counter_table_without_no_value/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold one warning whose `panel` is `Commands in the range` and whose `message` holds `No events in range`

### Requirement: The lint reports a blocked panel that does not name its issue

`src/devops_cli/grafana/linter.py` SHALL hold the table `_BLOCKED_PANEL_ISSUES` that maps the six `devops_cli:job_*` recording rules to `dan-petty/homelab#293`. For a dashboard that is not an upstream copy, the lint SHALL warn when a target selects a metric of that table and the panel description lacks the issue text. The warning SHALL name the panel and the issue.

#### Scenario: The table names the issue of each blocked metric

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_issues` reads `_BLOCKED_PANEL_ISSUES`
- **THEN** it holds 6 entries, each `dan-petty/homelab#293`, for the six `devops_cli:job_*` recording rules

#### Scenario: A blocked panel without its issue in the description

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_without_issue` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/blocked_panel_without_issue/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold one warning whose `panel` is `Job grade of the example` and whose `message` holds `dan-petty/homelab#293`

#### Scenario: A blocked panel that names its issue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_with_issue` lints the payload of that fixture with `dan-petty/homelab#293` added to the description of the panel
- **THEN** the lint gives no warning

### Requirement: Each counter panel states its empty case

Each panel of the seven dashboards that the change names SHALL set `fieldConfig.defaults.noValue` to `0` when it shows a count, to a text that names the missing measurement when it shows a share, and to `No events in range` when it shows a table or a time series. A panel that `dan-petty/homelab#293` blocks SHALL name that issue in its description instead.

#### Scenario: The counter panels of the seven dashboards

- **WHEN** `grep -c '"noValue"' k8s/devops/dashboards/*.json` runs
- **THEN** the counts are `ai-spend.json` 9, `devops-ai-rag.json` 10, `devops-cli.json` 5, `project-brain.json` 3, `roadmap-pipeline.json` 6, `roadmap-service-telemetry.json` 15, which sums to 48

### Requirement: The seven dashboards pass every empty-case rule

The seven dashboards under `k8s/devops/dashboards/` SHALL pass `devops grafana dashboards lint` with zero errors and zero warnings.

#### Scenario: Lint the product dashboards

- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** the command exits 0 and prints `Linted 7 dashboard(s), 194 panel(s): 0 error(s), 0 warning(s).`
