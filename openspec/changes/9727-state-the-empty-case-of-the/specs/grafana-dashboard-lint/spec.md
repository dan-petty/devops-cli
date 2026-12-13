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

### Requirement: Each counter panel states its empty case

Each panel of the seven dashboards that has one or more query targets SHALL set a non-empty `fieldConfig.defaults.noValue`. The 48 panels that #9527 names keep their own text: `0` when the panel shows a count, a text that names the missing measurement when it shows a share, and `No events in range` when it shows a table or a time series. Each other panel with a target SHALL set `No data in the selected range.` A panel that `dan-petty/homelab#293` blocks SHALL name that issue in its description and SHALL also state its empty case.

#### Scenario: The panels of the seven dashboards state the empty case

- **WHEN** `grep -c '"noValue"' k8s/devops/dashboards/*.json` runs
- **THEN** the counts are `ai-spend.json` 19, `devops-ai-rag.json` 12, `devops-cli.json` 16, `project-brain.json` 20, `project-metrics.json` 18, `roadmap-pipeline.json` 22 and `roadmap-service-telemetry.json` 54, one for each panel with a query target
