## MODIFIED Requirements

### Requirement: SLO blocks of the pipeline SLOs
The roadmap pipeline dashboard `k8s/devops/dashboards/roadmap-pipeline.json` SHALL hold, before the row `Roadmap Pipeline`, one block for each of the SLOs `sloth_service="roadmap-service", sloth_slo="rounds"` and `sloth_service="runner-jobs", sloth_slo="duration"`. Each block SHALL have a row, the four SLO tiles, the burn-rate chart and the budget chart.

#### Scenario: The dashboard lint accepts the SLO blocks
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** the command exits 0 and reports no error and no warning

### Requirement: SLO panels read recorded series and the worst row
Each query of an SLO block SHALL read only the `slo:*` series that the Sloth groups record, with the labels `sloth_service` and `sloth_slo`. The `rounds` queries SHALL filter by `$repo` and show the worst row.

#### Scenario: Promtool gives the expected values
- **WHEN** `uv run pytest tests/prometheus/test_dashboard_queries.py` runs `promtool` against `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`
- **THEN** the SLI, the budget left and the burn rates of both SLOs equal the expected values, the `rounds` values come from the worst row of the selected repository, and an hour that holds NaN adds no sample

#### Scenario: Each SLO series is a recorded name
- **WHEN** `uv run pytest tests/telemetry/test_telemetry_instruments.py` runs
- **THEN** each `slo:*` series that this dashboard reads is a name of `SLO_RECORD_NAMES`
