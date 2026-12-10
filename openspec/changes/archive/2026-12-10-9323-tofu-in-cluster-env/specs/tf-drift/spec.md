## ADDED Requirements

### Requirement: Exit 1 on a state read error

`devops tf drift` SHALL exit `1` and show the error lines of `tofu show -json` when that child exits with a code other than 0 in a directory with `.terraform`. The command exits `1` for each exit code of the child, also for `2`, the drift exit code. It MUST NOT report the state as unavailable with exit `0` for this case. With `--json` or `--format json`, the command SHALL write a drift report with `state_present` false and the error lines in `state_error`.

#### Scenario: State read fails

- **WHEN** `devops tf drift <dir>` runs in a directory with `.terraform`, and a fake `tofu` writes `Error: unable to load in-cluster configuration` to stderr and exits 1 or 2
- **THEN** the command output holds `Error: unable to load in-cluster configuration` and the command exits `1`

#### Scenario: State read fails with JSON output

- **WHEN** `devops tf drift <dir> --json` runs in a directory with `.terraform`, and a fake `tofu show -json` writes `no state` to stderr and exits 1
- **THEN** the output is a JSON drift report with `state_present` false and `no state` in `state_error`, and the command exits `1`
