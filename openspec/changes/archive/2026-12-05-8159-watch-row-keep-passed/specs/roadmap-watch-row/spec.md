## ADDED Requirements

### Requirement: Keep a passed run in the GraphQL rollup
The watch row SHALL keep the passed run of a check name when a newer run of the same name is skipped.

#### Scenario: A passed run and a newer skipped run
- **WHEN** the check-run nodes of a head hold a run of Fail-to-Pass Check with conclusion `success` and a newer run of Fail-to-Pass Check with conclusion `skipped`
- **THEN** `_latest_contexts` returns the node of the passed run and no node of the skipped run.

### Requirement: Keep a passed run on the REST read
The watch row MUST pass the names of the checks that hold a passed run to `read_check_runs` when it reads the check runs of a head over REST.

#### Scenario: REST read with a passed run and a newer skipped run
- **WHEN** the watch row reads a head over REST, and the head holds a passed run and a newer skipped run of Fail-to-Pass Check
- **THEN** the `keep_passed` argument that the row gives to `read_check_runs` holds `Fail-to-Pass Check`, and the row judges the check as passed.

### Requirement: The newest failed run wins
The watch row MUST judge the newest failed run of a check name, and not an older passed run of that name.

#### Scenario: A passed run and a newer failed run
- **WHEN** the check-run nodes of a head hold a run of Check A with conclusion `success` and a newer run of Check A with conclusion `failure`
- **THEN** `_latest_contexts` returns the node of the failed run and no node of the passed run.

### Requirement: A skipped run with no passed run stays skipped
The watch row MUST judge a check as skipped when its only run on the head is skipped.

#### Scenario: A skipped run with no passed run
- **WHEN** the check-run nodes of a head hold one run of Check B with conclusion `skipped` and no passed run of Check B
- **THEN** `_latest_contexts` returns the node of the skipped run.
