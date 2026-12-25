## MODIFIED Requirements

### Requirement: A failed OpenTofu child shows its error lines

Each `devops tf` mirror verb, and `devops tf deploy-cloud`, SHALL raise `SubprocessError` when its OpenTofu child exits with a code other than 0. The message SHALL name the command, the exit code and the stderr of the child, else its stdout. When the child wrote to the terminal itself, the message SHALL say that the output is above. The command SHALL exit with the exit code of the child. `graph`, `drift` and `converge` keep their own error paths.

#### Scenario: Fake tofu fails with an error line

- **WHEN** `devops tf init` or `devops tf plan` runs with a fake `tofu` that writes `Error: unable to load in-cluster configuration` to stderr and exits 1
- **THEN** the command output holds `Error: unable to load in-cluster configuration` and the command exits 1

#### Scenario: Plan with changes and a detailed exit code

- **WHEN** `devops tf plan <dir> -detailed-exitcode` runs with a fake `tofu` that writes `Plan: 0 to add, 1 to change, 0 to destroy.` to stdout and exits 2
- **THEN** the command output holds `Plan: 0 to add, 1 to change, 0 to destroy.` and the command exits 2

#### Scenario: An apply that asked fails

- **WHEN** `devops tf apply <dir>` runs on a terminal with a fake `tofu` that exits 3
- **THEN** the error says that the output is above, and the command exits 3

### Requirement: A failed child keeps its stdout beside its stderr

A `devops tf` command that captures the output of its `tofu` child SHALL, when the child exits non-zero, show the stdout of the child once, and SHALL put the stderr of the child in its error. When the child wrote no stderr, the error SHALL hold the stdout and the command SHALL NOT write it a second time. The command SHALL exit with the exit code of the child.

#### Scenario: A plan with changes and a warning

- **WHEN** a test runs `devops tf plan <dir> -detailed-exitcode` with a fake `tofu` that writes a plan to stdout and a warning to stderr and exits 2
- **THEN** the command exits 2, and its output holds the plan once and the warning

## ADDED Requirements

### Requirement: A run that asks for an approval uses the terminal

`devops tf apply` without `--auto-approve` and `--plan-file`, and `devops tf destroy` and `devops tf deploy-cloud` without `--auto-approve`, SHALL give the terminal to the `tofu` child that applies. When stdin is no terminal, or when an agent runs the command, the child SHALL read an empty input and the command SHALL capture its output. A run with one of these options SHALL capture the output of the child.

#### Scenario: A person applies on a terminal

- **WHEN** `devops tf apply <dir>`, `devops tf destroy <dir>` or `devops tf deploy-cloud --provider aws` runs on a terminal
- **THEN** the plan and the question of `tofu` appear before the person answers

#### Scenario: An apply with no terminal

- **WHEN** the same command runs with a pipe, `/dev/null` or a closed descriptor on stdin
- **THEN** `tofu` reads the end of the input, applies nothing and does not wait, and the command exits with the exit code of `tofu`

#### Scenario: An agent with a pseudo terminal

- **WHEN** an agent tool runs `devops tf apply <dir>` with a terminal on stdin
- **THEN** the child reads the end of the input and applies nothing, and the command masks a token in the plan

#### Scenario: An approved run on a terminal

- **WHEN** `devops tf apply --auto-approve <dir>` or `devops tf apply --plan-file <file> <dir>` runs on a terminal
- **THEN** the command captures the output of the child and shows it when the child ends

### Requirement: Only the person or tofu ends a run on the terminal

While `tofu` has the terminal, the time limit of a captured child SHALL NOT end it. After a Ctrl+C, the command SHALL send no other signal to the child, SHALL wait until it ends, and SHALL then exit with 130.

#### Scenario: A slow answer

- **WHEN** a person answers `yes` near the end of the limit of a captured child, and the apply runs past that limit
- **THEN** the apply runs to its end, and the command exits with the exit code of `tofu`

#### Scenario: Ctrl+C at the question or during the apply

- **WHEN** a person presses Ctrl+C one time while `tofu` asks or applies
- **THEN** `tofu` gets one SIGINT and no SIGTERM, saves its state and releases the lock, and the command then exits with 130
