# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Remove the custom import-graph selector`
- TO: `### Requirement: A changed run delegates the selection to pytest-testmon`

## MODIFIED Requirements

### Requirement: A changed run delegates the selection to pytest-testmon
`devops test run --changed` SHALL pass `--testmon` to pytest with no test path of its own.

#### Scenario: Changed run delegates to pytest-testmon
- **WHEN** `devops test run --changed` runs with a fake process runner
- **THEN** pytest receives `--testmon` with no test path argument, and no git subprocess runs
