# roadmap-project-review-readiness Specification

## Purpose

Define readiness command-row execution and credential inheritance for `devops roadmap review` (#9975).

## Requirements

### Requirement: Readiness command row OWN-6 inherits parent credentials
`_evaluate_command_row` SHALL invoke runnable `devops` readiness commands (including row `OWN-6`) with `isolate_env=False` so the child process receives its parent's GitHub App credentials.

#### Scenario: OWN-6 receives parent GitHub App key
- **WHEN** `evaluate_repository_readiness` runs row `OWN-6` with `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` set in the parent environment
- **THEN** the child `devops repos onboard` process receives that environment variable and records `met`
