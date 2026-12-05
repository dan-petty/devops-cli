## MODIFIED Requirements

### Requirement: Warning and error logs are exported via OTLP with trace correlation
When telemetry is enabled, log records of level WARNING and above, and the INFO records of the loggers `devops_cli.roadmap.job_result`, `devops_cli.command_result`, `devops_cli.usage` and `devops_cli.k8s.configmap`, SHALL be exported to the collector's `/v1/logs` endpoint carrying the active `trace_id` and `span_id`. The INFO records of each other logger SHALL NOT be exported. No exported log payload SHALL contain prompt or reply text.

#### Scenario: A warning is logged during command execution
- **WHEN** a command executes an active trace span and emits a warning log
- **THEN** the log record is exported to `/v1/logs` with `severityText` `WARN`
- **AND** the log record carries the active `traceId` and `spanId`
- **AND** the payload contains no prompt or reply preview text

#### Scenario: A failed command logs an error with trace context
- **WHEN** a command fails with an unhandled exception
- **THEN** an error log is exported to `/v1/logs` with `severityText` `ERROR`
- **AND** the log record carries the active `traceId` and `spanId`

#### Scenario: The record of a reported failure is exported at INFO
- **WHEN** a delegated command reports its own failure and exits with a non-zero code
- **THEN** its record on the logger `devops_cli.command_result` is exported to `/v1/logs` with `severityText` `INFO`
- **AND** the log record carries the `traceId` of the command span

#### Scenario: A usage error is an INFO event
- **WHEN** a person runs `devops gh prr list`
- **THEN** the export holds one `cli_usage_error` record with `severityText` `INFO`
