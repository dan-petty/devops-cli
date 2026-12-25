## ADDED Requirements

### Requirement: A Job that fails at its start gets the class job_start_failed
`classify_failure` SHALL return the class `job_start_failed`, with the action `retry`, when the text holds an error line of the CLI (`✗ <CODE>: `, with the code in capitals) and the caller supplies an empty result and 0 tokens. The names of the check tools in the text SHALL NOT change that class. The rule SHALL run after the rules of the causes and before the rules of the check tools. Evidence with no result or no token count SHALL NOT match the rule.

#### Scenario: A log with a pyright ignore warning and the error line
- **WHEN** the text quotes a source line with `# pyright: ignore[reportPrivateUsage]` and then holds the line `✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated`, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `job_start_failed` and `action_for` gives `retry`

#### Scenario: A real type error of a hook
- **WHEN** the text holds a real mypy error line and no error line of the CLI, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `types`

#### Scenario: A cause that an earlier rule finds
- **WHEN** the text holds an out-of-memory line and the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `oom`

#### Scenario: A Job that recorded tokens
- **WHEN** the text holds the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies an empty result and 40 tokens
- **THEN** the class is `ci_infra`

#### Scenario: A message with no error code
- **WHEN** the text holds the line `✗ Failed: the checks did not pass`, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `ci_infra`

#### Scenario: A caller that reports no Job
- **WHEN** the text quotes `# pyright: ignore[reportPrivateUsage]` and holds the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies no result and no token count
- **THEN** the class is `types`, as before

### Requirement: A Job that fails at its start is no attempt of its item
For a Job of the class `job_start_failed`, the round SHALL give back the attempt in `implement.attempts` and add 1 to `implement.continuations`. It SHALL write no `implement.stopped`, no `implement.failure` and no `roadmap job result:` line. It SHALL set the item to Ready, or to Planned when the plan is on the default branch. The comment SHALL say that the item needs no `implement: retry`. With `roadmap.implement.continuations_per_item` continuations used, the Job SHALL be a stop.

#### Scenario: A Staged item
- **WHEN** the record holds 2 attempts, a round creates a Job for a Staged item, and the Job fails with the class `job_start_failed`
- **THEN** the item is Ready, `implement.attempts` is `2`, `implement.continuations` is `1`, and the record holds no `implement.stopped` and no `implement.failure`
- **AND** the log of the round holds no `roadmap job result:` line for the Job

#### Scenario: A Planned item
- **WHEN** the plan of the item is on the default branch and its Job fails with the class `job_start_failed`
- **THEN** the item is Planned

#### Scenario: One item whose Jobs all fail at their start
- **WHEN** `roadmap.implement.continuations_per_item` is 2, and the Jobs of the first due item fail three times with the class `job_start_failed`
- **THEN** the third report sets the item to Blocked with `implement.failure` `job_start_failed`, and its comment gives `implement: retry` as the action
- **AND** the test Job of the held lane takes the next due item

#### Scenario: A closed item
- **WHEN** the item closed during the run and its Job fails with the class `job_start_failed`
- **THEN** the round writes no comment and no Status, and the failure counts in the record of the failures in a row

## MODIFIED Requirements

### Requirement: The Service counts the failures by class
When a round reports a Job that left a stop, the Service SHALL add 1 to `devops_cli_service_implement_failures_total` with the labels `class` and `repo` of the round. A Job with no result SHALL get the class of the tail of its log. The report SHALL name that class and the action left, and the round SHALL record the class in `implement.failure`. A Job of the class `job_start_failed` that is no stop SHALL add 1 with no `implement.failure`. A Job that ended with a result SHALL add nothing.

#### Scenario: A stop of the runner
- **WHEN** a round of `example/app` reports a Job whose item holds the stop with the class `parser`
- **THEN** the counter for `parser` and `example/app` grows by 1, the counter for `oom` does not change, and a second round adds nothing

#### Scenario: A Job with no result
- **WHEN** a round of `example/app` reports a Job that failed and left the item In Progress, and its log holds "out of memory"
- **THEN** the item is Blocked with `implement.failure` `oom`, the report names the class and the action left `raise_limit`, and the counter for `oom` and `example/app` grows by 1

#### Scenario: A Job with a result
- **WHEN** a round reports a Job that succeeded and left the item In Review
- **THEN** no counter changes

#### Scenario: A Job that failed at its start
- **WHEN** a round of `example/app` reports a Job of the class `job_start_failed` that is no stop
- **THEN** the counter for `job_start_failed` and `example/app` grows by 1, and the record holds no `implement.failure`
