## MODIFIED Requirements

### Requirement: The devops-cli dashboard opens with the golden signals of the devops commands
The first row of `devops-cli.json` SHALL be "Golden signals: devops commands", with four time series of `w12 h8`, two to a line, in the order latency (`s`), traffic (`short`), errors (`percentunit`) and saturation (`percentunit`). Traffic, errors and saturation SHALL start their y axis at 0.

#### Scenario: The first row is read
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-cli.json` runs
- **THEN** the first row is "Golden signals: devops commands" with panels starting with "Latency", "Traffic", "Errors" and "Saturation", units `s`, `short`, `percentunit` and `percentunit` at `(0, 1)`, `(12, 1)`, `(0, 9)` and `(12, 9)`, and zero lint errors

### Requirement: The breakdown tables of the devops-cli dashboard link to the golden signals
The row "Breakdown by command" SHALL hold a sorted bar gauge of the calls of each command, and a table of each command with the columns Calls, Errors, Error share, p50, p95 and p99 over `$__range`. The row "Sub-commands" SHALL hold the same table for each sub-command. Each table SHALL be sorted by Errors, then by Calls, and a row SHALL link to the dashboard with `var-command`, and `var-sub_command` for a sub-command, set to the row.

#### Scenario: The tables are read
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-cli.json` runs
- **THEN** the breakdown tables sort descending by Errors then Calls, link with `&var-command=${__data.fields.command}` and `&var-sub_command=${__data.fields.sub_command:percentencode}`, and report zero lint errors

#### Scenario: A command with no error series
- **WHEN** promtool evaluates the errors and the error share columns on fixture series where ci sends no error series
- **THEN** ci shows 0 errors and an error share of 0

### Requirement: The devops-cli dashboard opens on the last day
The dashboard SHALL open on `now-24h` and refresh each minute, because an OTLP series gets about 4 samples an hour.

#### Scenario: The defaults are read
- **WHEN** `uv run pre-commit run check-json --all-files --hook-stage manual` and `uv run devops grafana dashboards lint k8s/devops/dashboards/devops-cli.json` run
- **THEN** `devops-cli.json` validates with time range `now-24h` to `now` and refresh `1m`
