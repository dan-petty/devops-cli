## ADDED Requirements

### Requirement: A failed child keeps its stdout beside its stderr
A `devops tf` command whose `tofu` child exits non-zero SHALL show the stdout of the child once, and SHALL put the stderr of the child in its error. When the child wrote no stderr, the error SHALL hold the stdout and the command SHALL NOT write it a second time. The command SHALL exit with the exit code of the child.

#### Scenario: A plan with changes and a warning
- **WHEN** a test runs `devops tf plan <dir> -detailed-exitcode` with a fake `tofu` that writes a plan to stdout and a warning to stderr and exits 2
- **THEN** the command exits 2, and its output holds the plan once and the warning
