# Spec Delta

## ADDED Requirements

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
