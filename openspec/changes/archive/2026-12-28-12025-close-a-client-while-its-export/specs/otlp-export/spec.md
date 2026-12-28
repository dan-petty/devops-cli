## ADDED Requirements

### Requirement: Shutdown during the start of the export thread
The telemetry client SHALL start its periodic export thread and store it in `_periodic_export` under one lock, and SHALL hold that lock until `start` returns, so that `shutdown` SHALL NOT call `join` on a thread that has not started.

#### Scenario: Shutdown while the export thread starts
- **WHEN** a test holds `threading.Thread.start` for the thread `devops-otel-metrics` on an event, records the first metric of the client in a second thread, calls `shutdown` of the client in a third thread, and then sets the event
- **THEN** `shutdown` ends with no `RuntimeError`, and the `join` of the periodic export thread runs only after the held `start` returned

### Requirement: No export thread of the client outlives its shutdown
The telemetry client SHALL leave no live periodic export thread after `shutdown` returns. `_stop_periodic_export` SHALL set the stop event and read and clear `_periodic_export` under the lock that `_start_periodic_export` holds, so an export thread that starts while `shutdown` runs SHALL end before `shutdown` returns.

#### Scenario: The export thread ends after shutdown
- **WHEN** `shutdown` ends in the scenario above, while the export thread starts
- **THEN** `_periodic_export` is `None` and no thread named `devops-otel-metrics` is alive

### Requirement: A closed client starts no export thread
The telemetry client SHALL NOT start a periodic export thread when its periodic export has stopped, and SHALL NOT start one when it is closed. A metric, a span or a log that a closed client is asked for afterwards SHALL leave `_periodic_export` as `None`.

#### Scenario: A metric of a closed client
- **WHEN** a test shuts a client down and then records a metric on it
- **THEN** `_periodic_export` stays `None` and no thread named `devops-otel-metrics` is alive
