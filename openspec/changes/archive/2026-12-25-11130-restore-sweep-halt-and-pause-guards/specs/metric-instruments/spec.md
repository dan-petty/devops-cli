# metric-instruments Delta

## ADDED Requirements

### Requirement: A scheduled run that the pause stops sends the time of the stop
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_run_last_paused_timestamp_seconds` as a gauge with the unit `s` and no attribute. A scheduled roadmap run that the maintenance pause stops SHALL send it with the Unix time of the stop. The sweep does not stop, so it SHALL NOT send it.

#### Scenario: A pause stops a scheduled run
- **WHEN** `devops roadmap split --skip-if-paused` runs while the maintenance pause is in force
- **THEN** the collector receives one point of the pause gauge

## REMOVED Requirements

### Requirement: A run that the maintenance pause stops sends the time of the stop
**Reason**: Its scenario was a sweep that stops for the pause, and a sweep no longer stops.
**Migration**: Read "A scheduled run that the pause stops sends the time of the stop".
