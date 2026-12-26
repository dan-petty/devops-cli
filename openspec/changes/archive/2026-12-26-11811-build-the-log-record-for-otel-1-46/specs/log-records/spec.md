## ADDED Requirements

### Requirement: An exported log record holds its span in the context
The log bridge SHALL give the trace id, the span id and the trace flags of a record to the OpenTelemetry `LogRecord` as a span in its `context`, and MUST NOT give them as arguments of their own. The exported record SHALL hold the same trace id and span id.

#### Scenario: A record with a trace id and a span id
- **WHEN** the log bridge exports a WARNING record that has a trace id and a span id
- **THEN** the span in the context of the OpenTelemetry record has the two ids and the sampled flag, and the exported record has the same two ids

#### Scenario: A command that fails with opentelemetry 1.46
- **WHEN** a `devops` command ends with an error, with opentelemetry-sdk 1.46.2 and an enabled log export
- **THEN** the command prints its message and no traceback, and the collector receives one log record of the command
