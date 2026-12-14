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

A `devops tf` command that runs OpenTofu through `_run_tofu` SHALL raise `SubprocessError` when its OpenTofu child exits with a code other than 0. These are `init`, `plan`, `apply`, `destroy`, `output`, `validate`, `fmt`, `import`, `state`, `show`, `force-unlock` and `deploy-cloud`. The message SHALL name the command, the exit code and the stderr of the child, else its stdout. The command SHALL exit with the exit code of the child. `graph`, `drift` and `converge` keep their own error paths.

#### Scenario: Fake tofu fails with an error line

- **WHEN** `devops tf init` or `devops tf plan` runs with a fake `tofu` that writes `Error: unable to load in-cluster configuration` to stderr and exits 1
- **THEN** the command output holds `Error: unable to load in-cluster configuration` and the command exits 1

#### Scenario: Plan with changes and a detailed exit code

- **WHEN** `devops tf plan <dir> -detailed-exitcode` runs with a fake `tofu` that writes `Plan: 0 to add, 1 to change, 0 to destroy.` to stdout and exits 2
- **THEN** the command output holds `Plan: 0 to add, 1 to change, 0 to destroy.` and the command exits 2

### Requirement: A successful child shows its output
Each `devops tf` command that runs a `tofu` child, except `output`, SHALL write the stdout of a child that exits 0 to its own stdout and the stderr of that child to its own stderr. `devops tf output` reads the stdout of its child and prints it in the format that the caller chose.

#### Scenario: A plan shows its text
- **WHEN** a test runs `devops tf plan <dir>` with a fake `tofu` that writes `Plan: 1 to add` to stdout and a warning to stderr and exits 0
- **THEN** the command exits 0, and its output holds both lines

### Requirement: A failed child keeps its stdout beside its stderr
A `devops tf` command whose `tofu` child exits non-zero SHALL show the stdout of the child once, and SHALL put the stderr of the child in its error. When the child wrote no stderr, the error SHALL hold the stdout and the command SHALL NOT write it a second time. The command SHALL exit with the exit code of the child.

#### Scenario: A plan with changes and a warning
- **WHEN** a test runs `devops tf plan <dir> -detailed-exitcode` with a fake `tofu` that writes a plan to stdout and a warning to stderr and exits 2
- **THEN** the command exits 2, and its output holds the plan once and the warning
