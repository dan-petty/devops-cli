# roadmap-project-review-readiness Specification

## Purpose

Define readiness command-row execution and credential inheritance for `devops roadmap review` (#9975).

## Requirements

### Requirement: Readiness command row OWN-6 inherits parent credentials
`_evaluate_command_row` SHALL invoke runnable `devops` readiness commands (including row `OWN-6`) with `isolate_env=False` so the child process receives its parent's GitHub App credentials.

#### Scenario: OWN-6 receives parent GitHub App key
- **WHEN** `evaluate_repository_readiness` runs row `OWN-6` with `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` set in the parent environment
- **THEN** the child `devops repos onboard` process receives that environment variable and records `met`

### Requirement: A command row that times out is not readable
A readiness row that runs a devops command SHALL get the state `not readable` when the command runs out of time. The project-review run SHALL go on.

#### Scenario: The child command runs out of time
- **WHEN** the command of a row raises a timeout
- **THEN** the fact of the row has the state `not readable`
- **AND** the run does not fail
