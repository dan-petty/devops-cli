## MODIFIED Requirements

### Requirement: The job counter carries the row of the job
The run of a round SHALL add 1 to `devops_cli_service_jobs_total` with the labels `repo`, `lane`, `row` and `result` for each row that ends. It SHALL NOT count a lane batch as one job. The label `result` SHALL be `success`, `error`, `stopped` or `held`. A row that the stop of the Service ends SHALL count under `stopped`, and not under `error`.

#### Scenario: A row that succeeds
- **WHEN** `NO_MODEL_ROWS` runs the row `metrics` for `example/app` and the row succeeds
- **THEN** the job counter for `repo` `example/app`, `lane` `metrics`, `row` `metrics` and `result` `success` grows by 1

#### Scenario: Two rows of one batch
- **WHEN** one round of `NO_MODEL_ROWS` runs the rows `metrics` and `implement`, and both fail
- **THEN** the job counter for each row with `result` `error` grows by 1, and no series counts the batch

#### Scenario: A row that the stop of the Service ends
- **WHEN** the stop of the Service ends the row `implement` of `NO_MODEL_ROWS`
- **THEN** the job counter of that row with `result` `stopped` grows by 1, and the counter with `result` `error` does not change

### Requirement: The round failure counter counts a round that fails before its rows
The Service SHALL add 1 to `devops_cli_service_round_failures_total` with the labels `repo` and `lane` each time a round of a lane ends with an error that is not the stop of the Service. The Service SHALL create each `repo` and `lane` label set of the counter at zero when it starts. The Service SHALL NOT count a round that the stop of the Service ends.

#### Scenario: A round that fails before its first row
- **WHEN** `NO_MODEL_ROWS` runs a round for `example/app` and the job of the round raises an error before any row runs
- **THEN** the round failure counter with `repo` `example/app` and `lane` `metrics` grows by 1, and no series of the job counter grows for that round

#### Scenario: The counter exists at zero after start
- **WHEN** the Service starts with the repositories `example/app` and `example/tools`
- **THEN** the round failure counter exists at 0 for each repository and each lane of `service.lanes`

#### Scenario: A round that the stop of the Service ends
- **WHEN** the stop of the Service ends a round of `NO_MODEL_ROWS`
- **THEN** the round failure counter does not change
