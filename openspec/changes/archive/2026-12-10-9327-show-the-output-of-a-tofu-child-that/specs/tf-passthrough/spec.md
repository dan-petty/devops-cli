## ADDED Requirements

### Requirement: A successful child shows its output
Each `devops tf` command that runs a `tofu` child, except `output`, SHALL write the stdout of a child that exits 0 to its own stdout and the stderr of that child to its own stderr. `devops tf output` reads the stdout of its child and prints it in the format that the caller chose.

#### Scenario: A plan shows its text
- **WHEN** a test runs `devops tf plan <dir>` with a fake `tofu` that writes `Plan: 1 to add` to stdout and a warning to stderr and exits 0
- **THEN** the command exits 0, and its output holds both lines
