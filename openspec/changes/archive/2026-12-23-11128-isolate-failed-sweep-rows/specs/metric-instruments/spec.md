## MODIFIED Requirements

### Requirement: A complete sweep sends its time over OTLP
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_sweep_last_success_timestamp_seconds` as a gauge with the unit `s` and the attribute `repo`. A complete sweep of a repository SHALL send it with the Unix time of its end and the lower case repository name. A sweep that finds the lock of the repository held, or that has a failed row, SHALL send no value.

#### Scenario: A complete sweep
- **WHEN** `uv run pytest tests/telemetry/test_roadmap_sweep_gauges.py` runs a sweep of `Example/App` that completes
- **THEN** the collector receives one point of the gauge with `repo` `example/app`

#### Scenario: A row fails
- **WHEN** a row of the first of two repositories fails in `devops roadmap sweep`
- **THEN** the collector receives a point of the gauge for the second repository only

#### Scenario: The deadline ends a later repository
- **WHEN** a pod gets SIGTERM while it sweeps its second repository
- **THEN** the collector holds the success time of the first repository
