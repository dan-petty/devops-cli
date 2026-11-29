# command-telemetry Delta Specification

## ADDED Requirements

### Requirement: Usage errors flush metric exports before exit code 2
When `record_usage_error` records a usage error to `devops_cli_usage_error_total`, the CLI SHALL flush the active tracer metrics (`flush_tracer()`) before returning control so that root-level and subcommand usage errors export `devops_cli_usage_error_total` with labels `kind`, `command_path`, and `caller` prior to exiting with code 2, without shutting down the `MeterProvider`.

#### Scenario: Root unknown command exports counter before exit without test-triggered flush
- **WHEN** the CLI executes an unknown root command (`devops prr list`) against an OTLP fake collector
- **THEN** the command exits with code 2 and `otlp.received(OtlpSignal.METRICS)` already contains 1 point for `devops_cli_usage_error_total` with `kind="unknown_command"`, `command_path=""`, and `caller="person"` before any external `flush()` call

#### Scenario: Subsequent metrics still record after a usage error
- **WHEN** `record_usage_error` runs inside a process that subsequently emits another metric
- **THEN** the active `MeterProvider` remains open and exports the later metric normally
