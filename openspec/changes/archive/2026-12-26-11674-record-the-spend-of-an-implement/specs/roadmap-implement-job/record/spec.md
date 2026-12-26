# Spec Delta: roadmap-implement-job/record

## ADDED Requirements

### Requirement: The implement run records the spend of an agent crash after a model call
When an unexpected error ends the agent phase after at least one model request completed, the
phase `publish` SHALL write `implement.spend` with the tokens of the model calls of that run and
with the spend that the record held before the run. It SHALL write `implement.result` as `stopped`,
`implement.failure` as the class of the report and `implement.stop_error` as the class name of the
error.

#### Scenario: Crash after one model call
- **WHEN** a test runs the agent phase of an item with a model that answers one tool call and raises
  `RuntimeError` on its next request, and then runs the publish phase
- **THEN** the record of the item holds `implement.spend` with the input and output tokens of the
  answered call, `implement.result` equal to `stopped`, `implement.failure` equal to `ci_infra` and
  `implement.stop_error` equal to `RuntimeError`

### Requirement: An error before the first model call keeps the start failure
When an error that the agent phase does not handle, such as a `RuntimeError`, ends that phase
before any model request completed, the record SHALL hold no `implement.spend` and no
`implement.result`, and the round SHALL give the failed Job the class `job_start_failed` with
0 tokens and SHALL count the Job in the lane hold.

#### Scenario: Failure before the first model call
- **WHEN** a test runs the agent phase of an item with a model that raises `RuntimeError` on its
  first request, and reports the failed Job whose record holds no `implement.result` and no
  `implement.spend` and whose log holds an error line of the CLI
- **THEN** the implement result line holds the class `job_start_failed` and `tokens=0`, and the
  record holds no `implement.failure`
- **AND** 3 such Jobs of one repository in a row hold the implement lane of that repository

### Requirement: A Job with recorded spend and no result is no start failure and holds no lane
The round SHALL NOT give the class `job_start_failed` to a Job whose record holds tokens that no
earlier round counted, even when the Job recorded no `implement.result` and its log holds an error
line of the CLI. The class of such a Job SHALL be the class of its log, its pod end and its tokens
(`ci_infra` when no other rule matches). 3 such Jobs of one repository in a row SHALL NOT hold the implement lane.

#### Scenario: Crash with recorded spend
- **WHEN** a test reports an ended implement Job of an In Progress item whose record holds
  `implement.spend` with tokens, no `implement.result` and no `implement.stopped`, and whose log
  holds the line `agent call 1` of a tool call and then an error line of the CLI
- **THEN** the class of the Job is `ci_infra` and the item holds `implement.failure` equal to
  `ci_infra`

#### Scenario: Three spent crashes in a row
- **WHEN** a round reports 3 implement Jobs of one repository in a row, each with recorded spend and
  no result, and the runner image did not change
- **THEN** the record of the failures in a row holds no hold start time, and the round starts the
  Job of the next due item
