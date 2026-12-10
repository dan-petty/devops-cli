## ADDED Requirements

### Requirement: A failed OpenTofu child shows its error lines

When an OpenTofu child of a `devops tf` command exits with a code other than 0, the command SHALL raise `SubprocessError` whose message names the command, the exit code and the error lines of the child: its stderr, else its stdout. The command SHALL exit with the exit code of the child.

#### Scenario: Fake tofu fails with an error line

- **WHEN** `devops tf init` or `devops tf plan` runs with a fake `tofu` that writes `Error: unable to load in-cluster configuration` to stderr and exits 1
- **THEN** the command output holds `Error: unable to load in-cluster configuration` and the command exits 1

#### Scenario: Plan with changes and a detailed exit code

- **WHEN** `devops tf plan <dir> -detailed-exitcode` runs with a fake `tofu` that writes `Plan: 0 to add, 1 to change, 0 to destroy.` to stdout and exits 2
- **THEN** the command output holds `Plan: 0 to add, 1 to change, 0 to destroy.` and the command exits 2
