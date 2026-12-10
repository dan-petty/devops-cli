## ADDED Requirements

### Requirement: Exit 1 with the child's error lines when the state read fails

`devops tf drift` SHALL show the error lines of `tofu show -json` and exit `1` when that child exits non-zero, and SHALL keep the state-unavailable message and exit `0` when the directory holds no `.terraform` directory or when the child exits `0` with no output. A serialized result of a failed state read SHALL carry the error lines in the field that the command already writes for a failed child, `plan_error`.

#### Scenario: A failed `tofu show -json`
- **WHEN** a test runs `devops tf drift` on an initialized directory with a process fake whose `tofu show -json` writes `Error: unable to load in-cluster configuration` to stderr and exits 1
- **THEN** the output holds `Error: unable to load in-cluster configuration` and the command exits 1

#### Scenario: An uninitialized directory
- **WHEN** a test runs `devops tf drift` on a directory with no `.terraform` directory
- **THEN** the output holds the state-unavailable message and the command exits 0
