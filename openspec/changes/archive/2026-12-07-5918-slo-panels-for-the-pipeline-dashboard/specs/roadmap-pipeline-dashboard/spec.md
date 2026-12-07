# Spec Delta

## ADDED Requirements

### Requirement: SLO blocks of the pipeline SLOs
The roadmap pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold, before the row `Roadmap Pipeline`, one block for each of the SLOs `service="roadmap-service", slo="rounds"` and `service="runner-jobs", slo="duration"`. Each block SHALL have a row, the four SLO tiles, the burn-rate chart and the budget chart.

#### Scenario: The dashboard lint accepts the SLO blocks
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error and no warning

### Requirement: SLO panels read recorded series and the worst row
Each query of an SLO block SHALL read only the `slo:*` series that the Sloth groups record, with the labels `service` and `slo`. The `rounds` queries SHALL filter by `$repo` and show the worst row.

#### Scenario: Promtool gives the expected values
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs `promtool` against `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** the SLI, the budget left and the burn rates of both SLOs equal the expected values, the `rounds` values come from the worst row of the selected repository, and an hour that holds NaN adds no sample

#### Scenario: Each SLO series is a recorded name
- **WHEN** `uv run pytest tests/telemetry/test_telemetry_instruments.py` runs
- **THEN** each `slo:*` series that this dashboard reads is a name of `SLO_RECORD_NAMES`

### Requirement: The burn-rate chart has one page line for each window
The burn-rate chart SHALL draw the 1 h series against 13.44x and the 6 h series against 5.6x, with a y axis from 0 and the unit x.

#### Scenario: The chart holds its page lines
- **WHEN** a reader opens the panel `Rounds burn rate: 1 h and 6 h windows` or `Runner Jobs burn rate: 1 h and 6 h windows`
- **THEN** the targets with the constants 13.44 and 5.6 are the page lines, the target with the constant 1 is the budget pace, and the y axis starts at 0 with the unit x
