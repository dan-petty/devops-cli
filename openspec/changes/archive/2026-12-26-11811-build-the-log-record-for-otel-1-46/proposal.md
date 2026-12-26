# Proposal

## Why

With opentelemetry 1.46, each `devops` command that ends with an error prints a traceback after its message: `TypeError: LogRecord.__init__() got an unexpected keyword argument 'trace_id'` (#11811). The log bridge gives the span ids to `LogRecord` as arguments. opentelemetry-api deprecated these arguments in 1.35 and removed them in 1.46. The bridge also exports no log record then. `uv.lock` holds 1.45.3, and logfire-sdk 6.3.0 permits each version below 1.47. So an install without the lock file has the fault, and the next update of the lock file brings it to the images.

## What Changes

- The log bridge gives the trace id, the span id and the trace flags to `LogRecord` as a span in the argument `context`. Version 1.45.3 and version 1.46.2 both accept this form.
- Two tests that built a `LogRecord` with the removed arguments use the same form.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `log-records`: one ADDED requirement, "An exported log record holds its span in the context".

## Impact

- Code: `src/devops_cli/telemetry/logging_bridge.py`.
- The exported records have the same trace id, span id and flags as before.
- `uv.lock` does not change. The group "opentelemetry" of Renovate updates it.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

Checked on 2026-12-26 with two environments that differ only in the opentelemetry packages: 1.45.3 of the lock file, and 1.46.2.

- `devops grafana dashboards lint` with a path that does not exist, and a local collector. Before the change, 1.46.2 gives a traceback and no log record. After the change, both versions print the message only, and the collector gets one record with a trace id and a span id.
- The tests of `tests/telemetry`: 564 pass with each of the two versions. With the bridge before the change, the new test fails with both versions.

## Existing Tool Considered

`LogRecord` and `set_span_in_context` of opentelemetry-api, which the project already uses. The change adds no dependency.
