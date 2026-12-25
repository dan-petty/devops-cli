# roadmap-service-alerts Delta

## MODIFIED Requirements

### Requirement: The stalled sweep alert reads the configured repositories
`RoadmapSweepStalled` SHALL read each repository that has a series of `devops_cli_service_triggers_total` for `job="roadmap-service"`, but not the name `other`. It SHALL fire when such a repository has no success time that is less than 15 minutes old, and this state lasts for 25 minutes. The length of a stall SHALL NOT end the alert. It SHALL read no time of a maintenance pause, because a sweep during the pause runs its rows and sends its success time.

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
- **WHEN** `promtool test rules` evaluates sweeps that send a success time each 5 minutes in a pause until minute 1500, and no sweep after it
- **THEN** `RoadmapSweepStalled` is quiet at minutes 60 and 1535, and fires at minute 1540

#### Scenario: Healthy sweeps and a delivery of an unlisted repository
- **WHEN** `promtool test rules` evaluates complete sweeps of a repository from three pods, and a trigger series with the name `other`
- **THEN** `RoadmapSweepStalled` is quiet at minutes 30, 60 and 90
