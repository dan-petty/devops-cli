# Proposal: #11388

## Why

`devops telemetry test` printed "Test span emitted successfully!" as soon as the span ended. The span was then still in the batch buffer: the command did not flush and did not read the export result, so it printed success and exited 0 also when no collector listened (#11388). The MCP tool `telemetry_test` runs the same command.

## What Changes

- `devops telemetry test` flushes the tracer and prints success only when the collector took the export. A refused export gives the export error and exit 1.
- A flush that reaches its deadline of 5 seconds gives an error and exit 1.
- With telemetry off, or with a span that the trace sampler drops, the command says that it sent no span and exits 1.
- `OTelTelemetryClient.flush` returns whether every export ended by its deadline. Before, a caller could not tell a flush timeout from a success.
- The help of the command says that it reports the export result.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `otlp-export`: two requirements are added, one for the result of `telemetry test` and one for the value that `flush` returns.

## Impact

- Code: `src/devops_cli/commands/telemetry.py`, `src/devops_cli/telemetry/tracer.py` and `src/devops_cli/config/defaults.py`.
- Tests: `tests/commands/test_telemetry_cmd.py`, `tests/telemetry/test_flush_deadline.py` and the snapshot of the MCP tool listing.
- Documents: `docs/commands/telemetry.md`, `docs/CLI_REFERENCE.md` and `docs/MCP_TOOLS.md` are generated from the help of the command.

## Feasibility

The premise holds. On `origin/main` at `e3fa57555`, the command ends the span, prints the success line and calls no `flush` (`src/devops_cli/commands/telemetry.py:276-287`), and a test with a `FakeCollector` that refuses each connection gets exit 0.

- `flush` returned `None` at each of its early exits, so the command could not see a timeout. `export_successes` cannot replace that: the metric of the command counts there also when the span is still in flight.
- With the change, `devops telemetry test` with the endpoint `http://127.0.0.1:9` prints `Cannot connect to the collector` and exits 1, and a loopback server that answers 200 gives the success line and exit 0.

## Existing Tool Considered

The OpenTelemetry SDK, which the project uses, has `force_flush`, and the tracer calls it already. In `opentelemetry-sdk` the batch processor returns `True` also after an export that the collector refused, so the command reads the failure count of the tracer. No other tool is necessary. The change costs about 30,000 tokens and 1 hour, and deletes the success line that nothing proved.
