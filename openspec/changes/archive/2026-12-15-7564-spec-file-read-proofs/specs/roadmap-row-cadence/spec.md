## MODIFIED Requirements

### Requirement: The registry lists the gauges of the cadence
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_row_queue_items` as a gauge with the unit `1` and `devops_cli_roadmap_row_interval_seconds` as a gauge with the unit `s`, and `docs/TELEMETRY.md` SHALL list both.

#### Scenario: The registry and the document list the gauges
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs.
- **THEN** Both list `devops_cli_roadmap_row_queue_items` and `devops_cli_roadmap_row_interval_seconds` as gauges.
