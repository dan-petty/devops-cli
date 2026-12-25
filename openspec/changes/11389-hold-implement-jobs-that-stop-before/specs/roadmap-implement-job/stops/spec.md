## ADDED Requirements

### Requirement: A Job that stops before its first model call gets the class job_start_failed
`classify_failure` SHALL return the class `job_start_failed`, with the action `retry`, for evidence that holds a line of an error of the CLI of the form `✗ <CODE>: ` when the caller supplies an empty result and 0 tokens. The names of the check tools in the text and the log SHALL NOT change that class. The rule SHALL run after the causes that a pod reports and before the rules of the check tools. Evidence that leaves the result or the token count at `None` SHALL NOT match the rule.

#### Scenario: A log with a pyright ignore warning and the error line
- **WHEN** `classify_failure` reads the log of 2026-12-14, which holds a warning that quotes a source line with `# pyright: ignore[reportPrivateUsage]` and the line `✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated`, with an empty result and 0 tokens
- **THEN** the class is `job_start_failed` and `action_for` gives `retry`
- **AND** the test of `tests/roadmap/test_roadmap_failure.py` fails before the rule is added, which gave the class `types`

#### Scenario: A real mypy or pyright failure of a hook
- **WHEN** `classify_failure` reads the log of a check hook with a real mypy or pyright error line and no line of an error of the CLI
- **THEN** the class is `types`

#### Scenario: A cause that the pod reports next to the error line
- **WHEN** the log holds an out-of-memory line and the line `✗ UNEXPECTED_ERROR: any text`, and the Job spent no token
- **THEN** the class is `oom`, because the rules of the causes that a pod reports run first

#### Scenario: A stop after a model call
- **WHEN** a Job has an empty result, spent more than 0 tokens, and its log holds the line `✗ UNEXPECTED_ERROR: any text`
- **THEN** the class is not `job_start_failed`, the count of `job_start_failed` in the consecutive record stays 0, and no hold is set

#### Scenario: A message that the CLI prints without an error code
- **WHEN** the log holds the line `✗ Failed: the checks did not pass` and no line with an uppercase error code, and the caller supplies an empty result and 0 tokens
- **THEN** the class is not `job_start_failed`, because the pattern reads the error code in capitals and no `re.IGNORECASE`
- **AND** the class comes from the rules of the cause and of the check tools

#### Scenario: A caller that supplies no result or token count
- **WHEN** `classify_failure` reads text or a log that holds the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies neither `result` nor `tokens`
- **THEN** the class is not `job_start_failed`
- **AND** the class comes from the rules of the cause and of the check tools

### Requirement: A stop before the first model call counts no attempt of its item
A reported Job whose class is `job_start_failed` SHALL count no attempt of the item: the round SHALL give back `implement.attempts`, SHALL write no `implement.stopped`, no `implement.result` and no `implement.skips`, and SHALL write no `roadmap job result:` line. The round SHALL set the Status of the item to the Status that its plan gives when the item is In Progress for that Job alone, and SHALL NOT set the item Blocked. No person SHALL comment `implement: retry` for the item.

#### Scenario: A Job that stopped before its first model call
- **WHEN** an implement Job of an In Progress item stops with the class `job_start_failed` and left no result
- **THEN** the item goes back to `Ready` or `Planned` as its plan gives, `implement.stopped` is not set, and the Status is not Blocked
- **AND** `implement.attempts` holds the value before the Job, and no `roadmap job result:` line is written for the Job

#### Scenario: The metric counts the class
- **WHEN** a round reports a Job with the class `job_start_failed`
- **THEN** `devops_cli_service_implement_failures_total` increases by 1 with `class="job_start_failed"` and the consecutive record counts the stop

### Requirement: The class of a stop counts in the consecutive record of the repository
A round that reports a Job with the class `job_start_failed` SHALL write the stop into the consecutive failure record of its repository, with the time of the stop and the digest of the runner image of that Job, and SHALL NOT reset the record of a stop of another class to this class.

#### Scenario: A second stop in a row
- **WHEN** the record holds one stop of the class `job_start_failed` and a round reports a second one
- **THEN** the record holds count 2, the same `hold_since`, the new time, and the digest of the runner image of the second Job
- **AND** `implement.job_digest` of the item holds the digest that was read when the round created that Job

#### Scenario: A stop of another class after it
- **WHEN** the record holds 2 stops of the class `job_start_failed` and a round reports a stop of the class `types`
- **THEN** the record holds `types` with count 1 and no `hold_since`
