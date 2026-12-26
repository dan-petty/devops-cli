# Spec Delta: roadmap-implement-job/agent

## ADDED Requirements

### Requirement: The agent runner reports spend when an unexpected error ends a run after a model call
When an error that `_Conversation.turn` does not handle ends the run after at least one completed
model request, `run_agent` SHALL return an `AgentReport` with the `spend`, the reason, the class name
in `error`, the warnings and the tool statistics. The class SHALL be `refused_tool` for
a `SecurityError`, else the class that `classify_failure` gives to the text. An error that is no
`DevOpsCLIError` and no `TimeoutExpired` SHALL leave its masked traceback in one ERROR line of the
pod log.

#### Scenario: Unexpected error after one model call
- **WHEN** a model of `run_agent` answers one tool call and raises `RuntimeError` on its next request
- **THEN** `run_agent` returns a report with a non-empty `reason`, `failure` equal to
  `FailureClass.CI_INFRA`, `error` equal to `RuntimeError`, and `spend` with the input and output
  tokens of the answered call
- **AND** the log of the pod holds one ERROR line with the masked traceback of the error

#### Scenario: Error of the checkout after the model call
- **WHEN** the model answers one turn and a git call of the run after that turn raises
  `GitOperationError`
- **THEN** `run_agent` returns a report with the spend of that turn, `error` equal to
  `GitOperationError` and the class of its text, and the log holds no traceback

#### Scenario: A command that the process runner refuses after a model call
- **WHEN** the model answers one turn and a hook run after that turn raises `SecurityError`
- **THEN** the report holds the class `refused_tool`, and the item keeps `implement.failure` equal to
  `refused_tool`

### Requirement: An unexpected error before the first model call raises from the agent runner
When an unexpected error ends the run before any model request completed, `run_agent` SHALL raise
that error and SHALL return no report. For an error that the agent phase does not handle, that phase
SHALL then write no `outcome.json`, so the Job keeps no result and no spend.

#### Scenario: Unexpected error before the first model call
- **WHEN** a model of `run_agent` raises `RuntimeError` on its first request
- **THEN** `run_agent` raises `RuntimeError`

### Requirement: A refused key and a stop of the Service still raise after a model call
After a model request completed, `run_agent` SHALL raise `AICredentialsError`,
`GitHubUnauthenticatedError` and `ServiceStoppingError` as it does now, and SHALL return no report
for them.

#### Scenario: A refused key after one model call
- **WHEN** a model answers one tool call and the next request makes the model refuse the key
- **THEN** `run_agent` raises `AICredentialsError`
