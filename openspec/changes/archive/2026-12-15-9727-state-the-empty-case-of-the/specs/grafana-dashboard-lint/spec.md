# Spec Delta

## ADDED Requirements

### Requirement: A panel with a target and no text is reported

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report a warning for each panel that has one or more query targets and whose `fieldConfig.defaults.noValue` is unset or empty. The warning SHALL name the panel and `noValue`. A panel with no query target SHALL give no warning.

#### Scenario: A panel with a target and no text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` runs `test_a_panel_with_a_target_and_no_no_value_is_reported` on a complete dashboard whose one panel has a target and no `fieldConfig.defaults.noValue`
- **THEN** the test passes and the report holds one warning that names the panel and `noValue`

#### Scenario: A panel with no target

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` runs `test_a_row_and_a_text_panel_with_no_target_get_no_no_value_warning` on a row panel and a text panel that hold no target
- **THEN** the test passes and the report holds no `noValue` warning for either panel

### Requirement: A panel with a target and a text is accepted

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL report no finding for a panel that has one or more query targets and a non-empty `fieldConfig.defaults.noValue`.

#### Scenario: A panel with a target and a text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k no_value` runs `test_a_panel_with_a_target_and_a_no_value_is_accepted` on a complete dashboard whose one panel has a target and the text `No data in the selected range.`
- **THEN** the test passes and the report holds no finding for the panel

### Requirement: The seven dashboards state the empty case of every panel with a target

Each panel with a query target in the seven dashboards of `k8s/devops/dashboards/` SHALL set a non-empty `fieldConfig.defaults.noValue`.

#### Scenario: The product dashboards pass the rule

- **WHEN** `uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py -k product_dashboards` runs the test that holds every warning of the seven dashboards
- **THEN** the test passes and the lint reports no panel with a missing or empty `noValue`

## MODIFIED Requirements

### Requirement: The lint reports a stat or bar counter panel with no noValue

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL warn when a `stat`, `barchart` or `bargauge` panel applies `increase()` or `rate()` to a `_total` metric and its `noValue` is unset or empty, naming the panel and `noValue`. The broad rule also warns, giving two warnings. A panel with a `noValue` SHALL give no warning.

#### Scenario: A counter stat panel without a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_without_no_value` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/counter_without_no_value/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold two warnings whose `panel` is `Commands in the range`: the warning of the counter rule, whose `message` holds `counts a counter with no noValue`, and the warning of the broad rule, whose `message` holds `has a query target and no noValue`

#### Scenario: A counter stat panel with a noValue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_with_no_value` lints the payload of that fixture with `"noValue": "0"` added to the defaults of its panel
- **THEN** the report holds no warning

### Requirement: The lint reports a table counter panel without the no-events text

For a dashboard that is not an upstream copy, `devops grafana dashboards lint` SHALL warn when a `table` panel applies `increase()` or `rate()` to a `_total` metric and its `noValue` is not `No events in range`, naming the panel and `No events in range`. When `noValue` is unset or empty, the broad rule also warns, giving two warnings.

#### Scenario: A counter table panel without the no-events text

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k counter_table_without_no_value` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/counter_table_without_no_value/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold two warnings whose `panel` is `Commands in the range`: the warning of the table rule, whose `message` holds `No events in range`, and the warning of the broad rule, whose `message` holds `has a query target and no noValue`

### Requirement: Each counter panel states its empty case

Each panel with a query target in the seven dashboards SHALL set a non-empty `noValue`: the 48 panels of #9527 keep their count (`0`), share, or `No events in range` text, and each other panel with a target SHALL set `No data in the selected range.` Panels blocked by `dan-petty/homelab#293` SHALL name that issue in their description and state their empty case.

#### Scenario: The counter panels of the seven dashboards

- **WHEN** `grep -c '"noValue"' k8s/devops/dashboards/*.json` runs
- **THEN** the counts are `ai-spend.json` 19, `devops-ai-rag.json` 12, `devops-cli.json` 16, `project-brain.json` 20, `project-metrics.json` 18, `roadmap-pipeline.json` 22 and `roadmap-service-telemetry.json` 54, one for each panel with a query target
