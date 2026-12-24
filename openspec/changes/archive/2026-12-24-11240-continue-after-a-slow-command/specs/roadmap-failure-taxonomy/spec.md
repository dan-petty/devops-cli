## ADDED Requirements

### Requirement: An error of the workspace gives the run a class
When a `WorkspaceError` or an `OSError` stops the agent run of an implement, fix-checks or stage job, the agent phase SHALL end with a result and not with an exception. The report of an implement or fix-checks run SHALL hold the type and the text of the error and the class `ci_infra`. The outcome of a stage run SHALL hold the end `ci_infra`, or `setup` before the agent is ready, and the log SHALL hold the type and the masked text of the error.

#### Scenario: The host has no free file descriptor
- **WHEN** the workspace raises `OSError` with `Too many open files`, or `WorkspaceUnavailableError`, in a `shell` call of the implement agent
- **THEN** the report holds the class `ci_infra` and the name of the error, and the model got 1 request

#### Scenario: The host refuses to start a process
- **WHEN** the workspace raises `BlockingIOError` with `Resource temporarily unavailable` in a `shell` call of the implement agent
- **THEN** the report holds the class `ci_infra`, and not `provider`

#### Scenario: The same error in a stage run
- **WHEN** the workspace raises `OSError` in a tool call of the stage agent
- **THEN** the agent phase writes an outcome with the end `ci_infra`, and the log names the error
