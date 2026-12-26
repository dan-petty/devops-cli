# Spec Delta: roadmap-implement-job/agent

## ADDED Requirements

### Requirement: The agent runner reports spend when an unexpected error ends a run after a model call
When an error that `_Conversation.turn` does not handle ends the run of the agent after at least
one model request has completed, `run_agent` SHALL return an `AgentReport` with a reason, the class
`ci_infra`, and the `spend` of the requests and tokens of the conversation. The runner SHALL NOT
raise that error. The report SHALL hold the warnings that the run printed and the tool statistics of
the tool calls that it logged.

#### Scenario: Unexpected error after one model call
- **WHEN** a model of `run_agent` answers one tool call and raises `RuntimeError` on its next request
- **THEN** `run_agent` returns a report with a non-empty `reason`, `failure` equal to
  `FailureClass.CI_INFRA`, and `spend` with the input and output tokens of the answered call

#### Scenario: Error of the checkout after the model call
- **WHEN** the model answers one turn and a git call of the run after that turn raises
  `GitOperationError`
- **THEN** `run_agent` returns the same report, with the spend of that turn

### Requirement: An unexpected error before the first model call raises from the agent runner
When an unexpected error ends the run before any model request completed, `run_agent` SHALL raise
that error and SHALL return no report. The agent phase SHALL then write no `outcome.json`, so the
Job keeps no result and no spend.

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
