## MODIFIED Requirements

### Requirement: The burn rate shows each window against its page line
The burn-rate chart SHALL have y min 0 and the unit `x`, the 1 h and 6 h burn rates as series 1 and 2 querying the generated recording rules, and the constant lines of the page lines and the 1x pace. A page line SHALL be `share x window days x 24 / window hours`, with the share 2 % for 1 h and 5 % for 6 h. Each constant line SHALL be `red` or `text` with the line style `dots`, and each time series SHALL have the fill opacity 0.

#### Scenario: An SLO window of 30 days
- **WHEN** the test reads the burn-rate chart of a spec with a window of 30 days
- **THEN** the constant lines are `vector(14.4)` and `vector(6)` in `red` and `vector(1)` in `text`, each dotted

#### Scenario: An SLO of 99 % over 28 days
- **WHEN** the spec has the target 0.99 and a window of 28 days
- **THEN** the page lines are `vector(13.44)` and `vector(5.6)` and the 1 h recording rule expression divides by 0.01

### Requirement: The template build writes each dashboard next to its spec file
The `main` of `devops_cli.grafana.service_dashboard` SHALL write `<uid>.json` and `<uid>-rules.yaml` next to the spec file that it gets, for each spec of the file.

#### Scenario: A build into a folder
- **WHEN** `main` runs on a spec file with one spec in an empty folder
- **THEN** the folder holds the spec file, `<uid>.json`, and `<uid>-rules.yaml` holding the 1 h and 6 h burn-rate recording rules

## ADDED Requirements

### Requirement: Service dashboard burn-rate rules
The service dashboard generator SHALL write a Prometheus recording rule for each burn-rate window of each spec to `<uid>-rules.yaml` and SHALL query the recording rule in the burn-rate chart.

#### Scenario: Generated service dashboard burn rate
- **WHEN** `uv run pytest tests/grafana/test_grafana_dashboards.py -k service_dashboard_burn_rate` runs on a fixture `ServiceSpec`
- **THEN** the test passes, the generated dashboard target uses the recording rule metric, and the generated rules file holds the 1 h and 6 h recording rules
