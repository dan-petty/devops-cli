## ADDED Requirements

### Requirement: The stalled sweep alert reads the configured repositories
`RoadmapSweepStalled` SHALL read each repository that has a series of `devops_cli_service_triggers_total` for `job="roadmap-service"`, but not the name `other`. It SHALL fire when such a repository has no success time that is less than 15 minutes old, and this state lasts for 25 minutes. The length of a stall SHALL NOT end the alert. It SHALL NOT count the time in which the last value of `devops_cli_roadmap_run_last_paused_timestamp_seconds` for `job="roadmap-sweep"` is less than 15 minutes old.

#### Scenario: A stall of more than 1 day
- **WHEN** `promtool test rules` evaluates a sweep that completes at minute 0 and again at minute 1565, with no sample between
- **THEN** `RoadmapSweepStalled` is quiet at minute 35, fires at minutes 40 and 1560, and is quiet at minute 1570

#### Scenario: A repository with no sweep and a removed repository
- **WHEN** `promtool test rules` evaluates a repository with a trigger series and no success time, and a repository with an old success time and no trigger series
- **THEN** `RoadmapSweepStalled` fires at minute 25 for the first repository only

#### Scenario: The first minutes after a deployment
- **WHEN** `promtool test rules` evaluates a trigger series from minute 0 and a first success time at minute 25
- **THEN** `RoadmapSweepStalled` is quiet at minutes 20, 25 and 35

#### Scenario: A maintenance pause of more than 1 day
- **WHEN** `promtool test rules` evaluates a success time of minute 0 and a pause that stops the sweeps until minute 1500
- **THEN** `RoadmapSweepStalled` is quiet at minute 1535 and fires at minute 1540

#### Scenario: Healthy sweeps and a delivery of an unlisted repository
- **WHEN** `promtool test rules` evaluates complete sweeps of a repository from three pods, and a trigger series with the name `other`
- **THEN** `RoadmapSweepStalled` is quiet at minutes 30, 60 and 90

## MODIFIED Requirements

### Requirement: Failed jobs and a stalled sweep warn
`RoadmapServiceJobsFailing` SHALL fire with warning severity after 30 minutes when `repo_lane_row:devops_cli_service_jobs_total:increase1h` is above 0 for `result="error"` with no `result="success"` for the same `repo` and `row` (#4574). `RoadmapSweepStalled` SHALL fire with warning severity when no reconcile sweep of a repository completed in 15 minutes and this state lasts for 25 minutes.

#### Scenario: A row whose new error series reaches 3
- **WHEN** `promtool test rules` evaluates a recorded error series of one repository and row that reaches 3 in the hour with no recorded success
- **THEN** `RoadmapServiceJobsFailing` fires with that repository and row after 30 minutes

#### Scenario: A sweep with no success for 40 minutes
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_sweep_last_success_timestamp_seconds` for `job="roadmap-sweep"` that has not advanced for 40 minutes
- **THEN** `RoadmapSweepStalled` fires with the repository and severity `warning`
