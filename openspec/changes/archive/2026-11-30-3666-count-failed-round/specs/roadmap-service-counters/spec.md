## ADDED Requirements

### Requirement: The round failure counter counts a round that fails before its rows
The Service SHALL add 1 to `devops_cli_service_round_failures_total` with the labels `repo` and `lane` each time a round of a lane or a scoped update ends with an error that is not the stop of the Service. The Service SHALL create each `repo` and `lane` label set of the counter at zero when it starts. The Service SHALL NOT count a round that the stop of the Service ends.

#### Scenario: A round that fails before its first row
- **WHEN** the status lane runs a round for `example/app` and the job of the round raises an error before any row runs
- **THEN** the round failure counter with `repo` `example/app` and `lane` `status` grows by 1, and no series of the job counter grows for that round

#### Scenario: The counter exists at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the round failure counter exists at 0 for each repository and each lane of `service.lanes`

#### Scenario: A round that the stop of the Service ends
- **WHEN** the stop of the Service ends a round of the status lane
- **THEN** the round failure counter does not change

### Requirement: The rounds failing alert fires when a lane fails before any row runs
`RoadmapServiceRoundsFailing` SHALL fire when a repository and a lane have round failures in the last hour, and no job of that lane and repository counted in the same hour. Its `for` SHALL be 30 minutes.

#### Scenario: Rounds fail and no row of the lane runs
- **WHEN** `promtool test rules` evaluates a lane of `example/app` whose round failure counter grows and whose job counter does not grow
- **THEN** `RoadmapServiceRoundsFailing` fires with the labels `repo` `example/app` and `lane` `status`

#### Scenario: A row of the lane runs while the rounds fail
- **WHEN** `promtool test rules` evaluates a lane whose round failure counter grows and whose row `metrics` succeeds in the same hour
- **THEN** `RoadmapServiceRoundsFailing` does not fire
