# tf-passthrough Specification

## Purpose

Define directory-boundary argument pass-through, short-alias removal, zero-request `--dry-run` reporting, and `import`, `state`, `show`, and `force-unlock` mirror subcommands under `devops tf`.

## Requirements

### Requirement: Plan and mirror verb pass-through

Each `devops tf` mirror verb (`init`, `plan`, `apply`, `destroy`, `output`, `validate`, `fmt`) SHALL parse wrapper options before `<directory>` and pass every argument after `<directory>` to `tofu <verb>` unchanged, with `<directory>` as working directory.

#### Scenario: Plan flags reach tofu

- **WHEN** a test runs `devops tf plan <dir> -out=x.plan -lock=false` with a fake `tofu` executable
- **THEN** the fake records the argv `tofu plan -out=x.plan -lock=false` and the working directory `<dir>`

### Requirement: Colliding short aliases removed

All `devops tf` subcommands MUST NOT declare `-o`, `-v`, `-p`, or `-u` as wrapper short options while keeping existing long wrapper options before `<directory>`.

#### Scenario: Removed alias is rejected

- **WHEN** a test runs `devops tf plan -o x.plan <dir>` *(example)*
- **THEN** the command exits non-zero with an unknown option error and starts no `tofu` process

### Requirement: Import pass-through

The `devops tf import` command SHALL run `tofu import` in `<directory>` and forward every remaining argument unchanged.

#### Scenario: Import address and id reach tofu

- **WHEN** a test runs `devops tf import <dir> aws_instance.web i-123` with a fake `tofu` executable
- **THEN** the fake records `tofu import aws_instance.web i-123` and the working directory `<dir>`

### Requirement: State pass-through

The `devops tf state` command SHALL run `tofu state` in `<directory>` and forward every remaining argument unchanged.

#### Scenario: State list reaches tofu

- **WHEN** a test runs `devops tf state <dir> list` with a fake `tofu` executable
- **THEN** the fake records `tofu state list` and the working directory `<dir>`

### Requirement: Show pass-through

The `devops tf show` command SHALL run `tofu show` in `<directory>` and forward every remaining argument unchanged for a person caller, while refusing `-json` and `-show-sensitive` for an agent caller.

#### Scenario: Show JSON reaches tofu

- **WHEN** a test runs `devops tf show <dir> -json` as a person caller with a fake `tofu` executable
- **THEN** the fake records `tofu show -json` and the working directory `<dir>`

### Requirement: Force-unlock pass-through

The `devops tf force-unlock` command SHALL run `tofu force-unlock` in `<directory>` and forward every remaining argument unchanged.

#### Scenario: Force-unlock id reaches tofu

- **WHEN** a test runs `devops tf force-unlock <dir> -force 123456` with a fake `tofu` executable
- **THEN** the fake records `tofu force-unlock -force 123456` and the working directory `<dir>`

### Requirement: Zero-request dry run

Each `devops tf` mirror verb with `--dry-run` (`init`, `plan`, `apply`, `destroy`, `output`, `import`, `state`, `show`, `force-unlock`) SHALL print the full `tofu` argv (including forwarded trailing arguments) and the target `<directory>` without starting `tofu`.

#### Scenario: Dry run starts no process

- **WHEN** a test runs `devops tf plan --dry-run <dir> -out=x.plan` with a fake `tofu` executable
- **THEN** the output contains `tofu plan -out=x.plan` and `<dir>`, and the fake records zero calls

### Requirement: Command documentation

The change SHALL document the new `tf` mirror verbs and removed short aliases in `docs/commands/tf.md` and regenerate `docs/CLI_REFERENCE.md` from the command tree.

#### Scenario: Generated docs pass check

- **WHEN** `uv run devops docs generate && uv run devops docs check` runs
- **THEN** both exit 0 and `docs/commands/tf.md` lists `import`, `state`, `show`, and `force-unlock`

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

### Requirement: A successful child shows its output
Each `devops tf` command that runs a `tofu` child, except `output`, SHALL write the stdout of a child that exits 0 to its own stdout and the stderr of that child to its own stderr. `devops tf output` reads the stdout of its child and prints it in the format that the caller chose.

#### Scenario: A plan shows its text
- **WHEN** a test runs `devops tf plan <dir>` with a fake `tofu` that writes `Plan: 1 to add` to stdout and a warning to stderr and exits 0
- **THEN** the command exits 0, and its output holds both lines

### Requirement: A failed child keeps its stdout beside its stderr

A `devops tf` command that captures the output of its `tofu` child SHALL, when the child exits non-zero, show the stdout of the child once, and SHALL put the stderr of the child in its error. When the child wrote no stderr, the error SHALL hold the stdout and the command SHALL NOT write it a second time. The command SHALL exit with the exit code of the child.

#### Scenario: A plan with changes and a warning

- **WHEN** a test runs `devops tf plan <dir> -detailed-exitcode` with a fake `tofu` that writes a plan to stdout and a warning to stderr and exits 2
- **THEN** the command exits 2, and its output holds the plan once and the warning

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

### Requirement: A stopped command that writes the state lets tofu save it
`devops tf` SHALL run the `tofu` child of `apply`, `destroy`, `import`, `deploy-cloud`, the apply of `converge`, and `state` with any subcommand but `list`, `show` and `pull`, with the `interrupt_grace` of `DEFAULT_TF_INTERRUPT_GRACE_SECONDS`. Each other `tofu` child SHALL run without it. When a stop ends a captured child of `apply`, `destroy`, `import`, `state` or `deploy-cloud` that has the grace, the command SHALL show what the child wrote, with known secrets masked.

#### Scenario: One Ctrl+C in an approved apply
- **WHEN** a person presses Ctrl+C one time while `devops tf apply --auto-approve <dir>` applies
- **THEN** `tofu` gets one SIGINT and no SIGTERM, and the command shows the output of `tofu` and exits with 130

#### Scenario: The limit of an approved apply
- **WHEN** `devops tf apply --auto-approve <dir>` reaches the limit of 1800 s
- **THEN** `tofu` gets one SIGINT and up to 600 s to save its state, and the command shows the output of `tofu` and exits with 1

#### Scenario: A command that only reads
- **WHEN** a person presses Ctrl+C while `devops tf plan <dir>` runs
- **THEN** `tofu` gets the stop of any other child, and the command does not show the partial output
