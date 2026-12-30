# Spec Delta

## ADDED Requirements

### Requirement: The lint asks a blocked panel for its issue

`src/devops_cli/grafana/linter.py` SHALL hold the table `_BLOCKED_PANEL_ISSUES` that maps a recording rule to the issue that blocks it. For a dashboard that is not an upstream copy, the lint SHALL warn when a target selects a metric of that table and the panel description lacks the issue text. The warning SHALL name the panel and the issue.

#### Scenario: A blocked panel without its issue in the description

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_without_issue` runs the command `devops grafana dashboards lint --json tests/fixtures/dashboards/blocked_panel_without_issue/`
- **THEN** the command exits 0 and the `issues` of its JSON output hold one warning whose `panel` is `Job grade of the example` and whose `message` holds `dan-petty/homelab#293`

#### Scenario: A blocked panel that names its issue

- **WHEN** `uv run pytest -n 4 tests/grafana/test_dashboards_no_value.py -k blocked_panel_with_issue` lints the payload of that fixture with `dan-petty/homelab#293` added to the description of the panel
- **THEN** the lint gives no warning

## REMOVED Requirements

### Requirement: The lint reports a blocked panel that does not name its issue
**Reason**: One scenario held a copy of the table with its count. It fails for each correct change of the table.
**Migration**: Replaced by "The lint asks a blocked panel for its issue".
