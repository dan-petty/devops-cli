## MODIFIED Requirements

### Requirement: A run that the maintenance pause stops sends the time of the stop
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_run_last_paused_timestamp_seconds` as a gauge with the unit `s` and no attribute. A scheduled roadmap run that the maintenance pause stops SHALL send it with the Unix time of the stop. A scheduled roadmap run that the maintenance pause does not stop SHALL send it with 0, so the series exists while no pause is in force.

#### Scenario: A pause stops the sweep
- **WHEN** `devops roadmap sweep --skip-if-paused` runs while the maintenance pause is in force
- **THEN** the collector receives one point of the pause gauge and no point of the success gauge

#### Scenario: The pause does not stop a scheduled run
- **WHEN** `devops roadmap sweep --skip-if-paused` runs while no maintenance pause is in force
- **THEN** the collector receives one point of the pause gauge with no attribute and the value 0
