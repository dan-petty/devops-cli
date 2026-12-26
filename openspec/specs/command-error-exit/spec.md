# command-error-exit Specification

## Purpose
How a devops command reports a `DevOpsCLIError` that it raises: one error line with the error's message, the error's exit status, and no traceback, through the one exit seam of `new_typer()`.

## Requirements

### Requirement: A command reports a DevOpsCLIError in one line and exits with its status
When a command registered on a `new_typer()` app raises a `DevOpsCLIError`, the command SHALL print the error's message in one error line, with any Rich markup in it shown as text, and SHALL exit with the error's `exit_code`. It SHALL print no traceback.

#### Scenario: A command raises an error with markup in its message
- **WHEN** a command raises a `DevOpsCLIError` subclass with the message `the [bold]token[/bold] was refused` and `exit_code` 7
- **THEN** the command exits with status 7, prints one line that holds `the [bold]token[/bold] was refused`, and prints no traceback

#### Scenario: A callback that runs as a command raises an error
- **WHEN** an app callback with `invoke_without_command=True` raises a `DevOpsCLIError` subclass with `exit_code` 7
- **THEN** the command exits with status 7, prints one error line, and prints no traceback

#### Scenario: A sandbox dry run refuses a workspace
- **WHEN** `devops docker sandbox --dry-run true` or `devops test sandbox --dry-run pytest` refuses a workspace that holds a protected directory
- **THEN** the command exits with the status of `DockerSandboxError`, prints the refusal that names the workspace and the protected directory, and makes no engine call

### Requirement: Every command passes through the exit seam
Every app that a `devops` command group registers SHALL be a `new_typer()` app, and no command module SHALL report a `DevOpsCLIError` itself.

#### Scenario: The registered apps
- **WHEN** the apps of every command group in `devops_cli.main` are walked
- **THEN** each app is an `OTelTyper`

#### Scenario: The command modules
- **WHEN** the modules under `src/devops_cli/commands/` are parsed
- **THEN** none passes `exit_on=`, names `exit_on_error`, or raises `typer.Exit(<error>.exit_code)` in an `except`

### Requirement: A command run from a deleted working directory stops with one error line
When a command registered on a `new_typer()` app starts, or a person runs a command group that the `devops` entry point loads, and the working directory of the process no longer exists, the command SHALL print one error line that says so, SHALL exit with status 1, and SHALL print no traceback and run no body. The entry point then prints its `Elapsed` line when stderr is a terminal. A help query SHALL skip the check.

#### Scenario: A command starts after its working directory was removed
- **WHEN** the working directory of the process is removed and a person runs a command of a `new_typer()` app
- **THEN** the command exits with status 1, prints one error line that says the working directory does not exist, prints no traceback, and does not run its body

#### Scenario: A command group that runs as a command starts after its working directory was removed
- **WHEN** the working directory of the process is removed and a person runs `devops scan` or `devops --dry-run scan`
- **THEN** the command exits with status 1, prints one error line that says the working directory does not exist, and prints no traceback

#### Scenario: A command group shows its help
- **WHEN** the working directory of the process is removed and a person runs `devops gh --help`
- **THEN** the command prints the help of the group and exits with status 0

### Requirement: A command reports a review session file that does not validate in one error line
When a review command reads a review session file that fails validation, the command SHALL print one error line that names the file path and the dotted field path of each failure, and SHALL exit with code 1. It SHALL print no traceback. This holds for `devops review findings`, `devops review verify`, `devops review intake` and `devops review corpus score`.

#### Scenario: A findings.json lacks a required field
- **WHEN** a `findings.json` has no `network_references.0.reputation.outcome` and a person runs `devops review findings`
- **THEN** the command exits with code 1, prints one error line that holds the file path and `network_references.0.reputation.outcome`, and prints no traceback

#### Scenario: Each reader reports the same file the same way
- **WHEN** a person runs `devops review verify`, `devops review intake` or `devops review corpus score` on that session
- **THEN** each command exits with code 1, prints one error line that holds the file path and `network_references.0.reputation.outcome`, and prints no traceback

### Requirement: Details bound in the base exception
`DevOpsCLIError` SHALL limit each string value of `details` (top-level and nested) to `CONST_MAX_ERROR_DETAIL_LENGTH` characters after it masks secrets.

#### Scenario: A long detail is cut in the constructor
- **WHEN** a test constructs `DevOpsCLIError` with a top-level `details` value and a nested `details` value of 257 characters
- **THEN** each stored string value in `details` has length `CONST_MAX_ERROR_DETAIL_LENGTH` (256)

### Requirement: Manual detail slices are removed
A call site in `src/` SHALL NOT truncate a value that it passes into `details` with a `[:256]` or `[:CONST_MAX_ERROR_DETAIL_LENGTH]` slice.

#### Scenario: No manual detail slices remain in src
- **WHEN** a test scans every `details` keyword argument in `src/` with `ast`
- **THEN** it reports zero `[:256]` or `[:CONST_MAX_ERROR_DETAIL_LENGTH]` slices

### Requirement: CLI boundary reports an unexpected exception
The CLI entry point SHALL map an exception that is not a `DevOpsCLIError`, `typer.Exit`, or `typer.TyperException` to exit code `CONST_EXIT_FAILURE` and error code `UNEXPECTED_ERROR` (`UnexpectedError`).

#### Scenario: A ValueError at the CLI boundary
- **WHEN** a command invoked through the CLI entry point raises an unexpected `ValueError`
- **THEN** the CLI exits with `CONST_EXIT_FAILURE` and prints `UNEXPECTED_ERROR` without a traceback on stdout

### Requirement: Bare built-in raises outside validators are prohibited by ast-grep
The rule `.ast-grep/rules/no-bare-builtin-raise.yml` SHALL fail on bare `ValueError`, `RuntimeError`, and `TypeError` raises in `src/` outside Pydantic `@*validator` functions, and SHALL report 0 findings on `src/`.

#### Scenario: The ast-grep rule scan and tests pass
- **WHEN** `ast-grep scan` runs on `src/` and `ast-grep test` runs on `.ast-grep/rule-tests/`
- **THEN** both exit 0 with zero findings

### Requirement: The telemetry profile command raises a typed error for each refusal

`devops telemetry profile` SHALL raise a `DevOpsCLIError` subclass for each refusal and SHALL NOT print the error itself. `ConfigurationError` names an argument that is not a `devops` command line, telemetry export off, and no `tempo.url`. `ValidationError` names neither a command nor `--trace-id`. `TelemetryError` names a trace that reached Tempo with no span. The `new_typer()` exit seam SHALL print the message in one error line and exit with the status of the error.

#### Scenario: The argument is not a devops command line

- **WHEN** a person runs `devops telemetry profile 'ls'` with telemetry export on
- **THEN** the command exits with status 1, prints one error line that holds the message of `MESSAGES.telemetry.profile_devops_only`, and starts no child process
- **AND** the span `cli.telemetry-profile-cmd` holds the `error.type` `ConfigurationError` and its `error.message`, and the span `cli.telemetry` holds the same `error.type`

#### Scenario: Neither a command nor a trace id is given

- **WHEN** a person runs `devops telemetry profile` with no argument and no `--trace-id`
- **THEN** the command exits with status 2 and prints one error line that names `--trace-id`
- **AND** the span `cli.telemetry-profile-cmd` holds the `error.type` `ValidationError`

#### Scenario: Telemetry export is off

- **WHEN** a person runs `devops telemetry profile 'devops version'` with `telemetry.enabled` false
- **THEN** the command exits with status 1, prints one error line that names `telemetry.enabled`, and starts no child process

#### Scenario: No Tempo URL is configured

- **WHEN** a person runs `devops telemetry profile --trace-id <trace>` with no `tempo.url` setting
- **THEN** the command exits with status 1 and prints one error line that names `devops config set tempo.url`
- **AND** the span `cli.telemetry-profile-cmd` holds the `error.type` `ConfigurationError` and its `error.message`

#### Scenario: Tempo holds no span for the trace

- **WHEN** a person runs `devops telemetry profile --trace-id <trace>` and Tempo answers with no span for that trace within the poll bound
- **THEN** the command exits with status 1 and prints one error line that names the trace, the Tempo URL and the poll bound
- **AND** the span `cli.telemetry-profile-cmd` holds the `error.type` `TelemetryError`

### Requirement: The push-secrets command raises a typed error for each refusal

`devops k8s push-secrets` SHALL raise its plan-problem exit from a `ClusterSecretPushError` whose message is the problem text, and SHALL raise a `ValidationError` with exit status 2 for an unknown `--only` name and for an unknown `--stack`. The message text and the exit status of each refusal SHALL stay as they are.

#### Scenario: The plan reports a problem

- **WHEN** a person runs `devops k8s push-secrets` and the plan reports a missing keyring source or a live value that differs from the keyring
- **THEN** the command exits with status 1 and prints one error line that holds `Cluster Secrets not pushed; nothing was written.` and the problem text
- **AND** the span `cli.push-secrets` holds the `error.type` `ClusterSecretPushError` and its masked `error.message`, and the span `cli.k8s` holds the same `error.type`

#### Scenario: An unknown only name

- **WHEN** a person runs `devops k8s push-secrets --only llm/nope`
- **THEN** the command exits with status 2, prints one error line that names `llm/nope` and the known names, and makes no kubectl request
- **AND** the span `cli.push-secrets` holds the `error.type` `ValidationError`

#### Scenario: An unknown stack

- **WHEN** a person runs `devops k8s push-secrets --stack nope`
- **THEN** the command exits with status 2 and prints one error line that names `nope` and the known stacks
- **AND** the span `cli.push-secrets` holds the `error.type` `ValidationError`

### Requirement: The telemetry connect command raises a typed error when the collector does not answer

`devops telemetry connect` SHALL raise a `TelemetryError` whose message names the collector endpoint and its health reply when the collector does not answer. It SHALL NOT print the error itself. The exit status SHALL stay 1.

#### Scenario: The collector does not answer

- **WHEN** a person runs `devops telemetry connect` and the collector health probe reports that the collector does not answer
- **THEN** the command exits with status 1 and prints one error line that names the collector endpoint and the health reply
- **AND** the span `cli.telemetry-connect-cmd` holds the `error.type` `TelemetryError` and the same message in `error.message`, and the span `cli.telemetry` holds the same `error.type`

### Requirement: The telemetry freshness command raises a typed error when --report is not given

`devops telemetry freshness` SHALL raise a `ValidationError` whose message names the missing `--report` option when `--report` is not given. It SHALL NOT print the error itself. The exit status SHALL stay 1.

#### Scenario: --report is not given

- **WHEN** a person runs `devops telemetry freshness` with no `--report` option
- **THEN** the command exits with status 1 and prints one error line that names `--report`
- **AND** the span `cli.telemetry-freshness-cmd` holds the `error.type` `ValidationError` and the same message in `error.message`, and the span `cli.telemetry` holds the same `error.type`

### Requirement: Job-mode unexpected errors print a masked traceback to stderr
When an unexpected exception escapes a command in a cluster pod (`runs_in_cluster()` is true via `KUBERNETES_SERVICE_HOST`), the CLI SHALL write its masked traceback to stderr before the `UNEXPECTED_ERROR` line, so the error line is the last line of the log. The CLI SHALL NOT print a traceback on a workstation, for a `DevOpsCLIError`, or for a declined prompt (`None`).

#### Scenario: Unexpected error in a cluster pod
- **WHEN** `KUBERNETES_SERVICE_HOST` is set and a command raises an unhandled `RuntimeError`
- **THEN** the CLI exits with status 1 and writes `Traceback (most recent call last):` and the failing frame to stderr, then the `UNEXPECTED_ERROR` line as the last line, with no traceback on stdout

#### Scenario: Workstation, reported error, and declined prompt omit tracebacks
- **WHEN** `KUBERNETES_SERVICE_HOST` is unset, or `_print_unexpected_traceback` receives a `DevOpsCLIError` or `None`
- **THEN** stderr holds no `Traceback (most recent call last):` line
