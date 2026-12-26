# Spec Delta

## MODIFIED Requirements

### Requirement: A lost fix round gets the next attempt
When the last attempt of a unit is a lost round, the watch row SHALL create the next attempt, named from `<pr>:<head>:<check>#<n>`, after a wait of 30 minutes doubled at each attempt up to 2 hours, and at most `roadmap.implement.continuations_per_item` attempts after the first. Each other round SHALL end its unit. In mode `plan`, only a Job with no result line gets the next attempt, because only the unit record holds the class.

#### Scenario: The next attempt waits
- **WHEN** a fix Job ended with no result line and the failure class `ci_infra`
- **THEN** no Job is created before 30 minutes, and attempt 2 is created after them

#### Scenario: The attempts stop at the cap
- **WHEN** `roadmap.implement.continuations_per_item` is 1 and each attempt ends with no result line and the failure class `ci_infra`
- **THEN** the unit has 2 Jobs and no third

#### Scenario: A result line ends the unit
- **WHEN** the Job of a unit ended with a result line of a round that is not lost, such as `failed` with the class `limit_reached` or with no class
- **THEN** the watch row creates no other Job for that head and check

#### Scenario: A Job that its deadline ended gets no next attempt
- **WHEN** the Job of a unit has the outcome `deadline`, and the watch row runs a day later
- **THEN** the watch row creates no other Job for that head and check

#### Scenario: The model gateway ended the round
- **WHEN** the Job of a unit ended with the result `failed` and the class `provider`
- **THEN** the watch row logs and counts the attempt as `failed`, and it creates attempt 2 after 30 minutes

#### Scenario: A unit that ended for its memory gets no next attempt
- **WHEN** the Job of a unit ended with the outcome `none` and the class `oom`
- **THEN** the watch row records the class `oom` and creates no other Job for that head and check

### Requirement: One rule says that a fix round is lost
A fix round is lost when its result line says `failed` with a class whose action in `ACTION_BY_CLASS` is `retry`, or when its Job has the outcome `none` with no failure class or with a class whose action is `retry`. An outcome `none` with a class whose action is another action, such as `oom` with `raise_limit`, SHALL end its unit. The watch row and the step SHALL read this one rule.

#### Scenario: A class with the action retry
- **WHEN** the result of a round is `failed` with the class `provider`, `timeout` or `ci_infra`
- **THEN** the round is lost

#### Scenario: A round that judged the work
- **WHEN** the result of a round is `failed` with no class, with `limit_reached` or with `test`
- **THEN** the round is not lost

#### Scenario: Another outcome with a class that has the action retry
- **WHEN** a Job has the outcome `deadline` with the class `timeout`, `wait` with the class `ci_infra`, or `skipped` with the class `head_moved`
- **THEN** the round is not lost

#### Scenario: A no-result round with the class oom
- **WHEN** a Job has the outcome `none` and the class `oom`
- **THEN** the round is not lost, and its unit gets no next attempt

#### Scenario: A no-result round with a retry class
- **WHEN** a Job has the outcome `none` and the class `ci_infra` or `network`
- **THEN** the round is lost, and its unit gets its next attempt

#### Scenario: A no-result round with no class
- **WHEN** a Job has the outcome `none` and no failure class
- **THEN** the round is lost
