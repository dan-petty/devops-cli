## ADDED Requirements

### Requirement: The stalled sweep alert ignores a pause and a removed repository
`RoadmapSweepStalled` SHALL fire only for a repository that has a series of `devops_cli_service_triggers_total` for `job="roadmap-service"`. It SHALL NOT fire while the last value of `devops_cli_roadmap_run_last_paused_timestamp_seconds` for `job="roadmap-sweep"` is less than 15 minutes old. It SHALL read the last success time of the past day, so a stall of more than 1 hour keeps the alert until the next complete sweep.

#### Scenario: A repository that left the configuration
- **WHEN** `promtool test rules` evaluates a success time that is 16 minutes old for a repository with no trigger series
- **THEN** `RoadmapSweepStalled` does not fire for that repository

#### Scenario: A maintenance pause
- **WHEN** `promtool test rules` evaluates a success time that does not advance while a pause stops the sweeps until minute 25
- **THEN** `RoadmapSweepStalled` is quiet at minute 39 and fires at minute 41

#### Scenario: A stall of more than 1 hour
- **WHEN** `promtool test rules` evaluates a sweep that completes at minute 0 and again at minute 140, with no sample between
- **THEN** `RoadmapSweepStalled` fires at minute 130 and is quiet at minute 142
