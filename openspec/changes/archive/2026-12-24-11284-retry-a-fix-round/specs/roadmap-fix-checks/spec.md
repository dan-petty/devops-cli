## RENAMED Requirements

- FROM: `### Requirement: A fix Job with no result line gets the next attempt`
- TO: `### Requirement: A lost fix round gets the next attempt`

## ADDED Requirements

### Requirement: One rule says that a fix round is lost
A fix round is lost, because it did not judge the work, when its Job has the outcome `none`, or when its result line says `failed` with a class whose action in `ACTION_BY_CLASS` is `retry`. The watch row and the step SHALL read this one rule.

#### Scenario: A class with the action retry
- **WHEN** the result of a round is `failed` with the class `provider`, `timeout` or `ci_infra`
- **THEN** the round is lost

#### Scenario: A round that judged the work
- **WHEN** the result of a round is `failed` with no class, with `limit_reached` or with `test`
- **THEN** the round is not lost

#### Scenario: Another outcome with a class that has the action retry
- **WHEN** a Job has the outcome `deadline` with the class `timeout`, `wait` with the class `ci_infra`, or `skipped` with the class `head_moved`
- **THEN** the round is not lost

### Requirement: The step records the end of a round that is not lost
For a round that ended with no repair, the step SHALL write `fix_checks.key`, `fix_checks.result` and the failure class in `fix_checks.failure`. For a lost round it SHALL write none of the three, so the next attempt runs on the same head and check.

#### Scenario: The model gateway ended the round
- **WHEN** the agent phase of a round ends `failed` with the class `provider`, and the step runs again on the same head and check
- **THEN** the first run returns `failed` with the class `provider` and writes none of the three keys, and the second run makes a round

#### Scenario: The agent used its limit
- **WHEN** the agent phase of a round ends `failed` with the class `limit_reached`
- **THEN** the step records `fix_checks.result` as `failed` and `fix_checks.failure` as `limit_reached`, and the next run on that head and check returns `skipped`

## MODIFIED Requirements

### Requirement: A lost fix round gets the next attempt
When the last attempt of a unit is a lost round, the watch row SHALL create the next attempt, named from `<pr>:<head>:<check>#<n>`, after a wait of 30 minutes doubled at each attempt up to 2 hours, and at most `roadmap.implement.continuations_per_item` attempts after the first. Each other round SHALL end its unit. In mode `plan`, only a Job with no result line gets the next attempt, because only the unit record holds the class.

#### Scenario: The next attempt waits
- **WHEN** a fix Job ended with no result line
- **THEN** no Job is created before 30 minutes, and attempt 2 is created after them

#### Scenario: The attempts stop at the cap
- **WHEN** `roadmap.implement.continuations_per_item` is 1 and each attempt ends with no result line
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

### Requirement: The item record keeps the attempts of a fix unit
In mode `on`, the watch row SHALL write the attempt, the outcome, the failure class and the next allowed time of each fix Job that it reports in the item record `fix_checks.units`, keyed by `<pr>:<head>:<check>`, and a unit with no Job SHALL take its last attempt from that record, so the TTL of a Job resets nothing. Mode `plan` SHALL write no record.

#### Scenario: The attempt after the TTL is the next attempt
- **WHEN** in mode `on` attempt 1 of a unit ended with no result line, the TTL deleted it, and the unit is due a day later
- **THEN** the watch row creates attempt 2

#### Scenario: An error in the record ends the unit after the TTL
- **WHEN** in mode `on` the Job of a unit ended with the outcome `error` and the TTL deleted it
- **THEN** the watch row creates no Job for that unit

#### Scenario: Mode plan writes no unit record
- **WHEN** in mode `plan` the watch row reports an ended fix Job
- **THEN** the item record holds no `fix_checks.units`

#### Scenario: A record of an earlier release
- **WHEN** a unit record holds the attempt, the outcome `failed` and the next allowed time, and no class or a text that names no class
- **THEN** the watch row reads the record with no class, and the unit stays ended
