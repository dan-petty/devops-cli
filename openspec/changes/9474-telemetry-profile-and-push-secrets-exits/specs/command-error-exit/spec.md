## ADDED Requirements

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

- **WHEN** a person runs `devops telemetry profile devops version` with `telemetry.enabled` false
- **THEN** the command exits with status 1, prints one error line that names `telemetry.enabled`, and starts no child process
- **AND** the span `cli.telemetry-profile-cmd` holds the `error.type` `ConfigurationError`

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
