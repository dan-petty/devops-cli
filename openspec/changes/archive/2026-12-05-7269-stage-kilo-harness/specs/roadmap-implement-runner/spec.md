## ADDED Requirements

### Requirement: Runner tool registry holds Kilo
`RUNNER_TOOLS` SHALL include `_devtools("kilo", "job:stage")` with source `ToolSource.DEVTOOLS`, check `("kilo", "--version")`, and reason `job:stage`, and `NOT_IN_RUNNER` SHALL NOT contain `kilo`.

#### Scenario: Registry holds the Kilo entry
- **WHEN** tests inspect `RUNNER_TOOLS` and `NOT_IN_RUNNER`
- **THEN** `kilo` is present in `RUNNER_TOOLS` with `ToolSource.DEVTOOLS`, check `("kilo", "--version")`, and reason `job:stage`, and absent from `NOT_IN_RUNNER`
