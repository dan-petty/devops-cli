## ADDED Requirements

### Requirement: Exit 1 on a state read error

`devops tf drift` SHALL exit `1` and show the error lines of `tofu show -json` when that child exits with a code other than 0 in a directory with `.terraform`. It MUST NOT report the state as unavailable with exit `0` for this case.

#### Scenario: State read fails

- **WHEN** `devops tf drift <dir>` runs in a directory with `.terraform`, and a fake `tofu` writes `Error: unable to load in-cluster configuration` to stderr and exits 1
- **THEN** the command output holds `Error: unable to load in-cluster configuration` and the command exits `1`
