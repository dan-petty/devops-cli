# Design: #8495

## Context

`tests/crypto/test_ssh.py:918` reads each request of `github_api.sent` with `json.loads`. In shard 5 of run 47395558257, one entry held a protobuf body, so the case failed with `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x8f in position 1`.

The body is an OTLP export request: `0x0a` is field 1 of `ExportTraceServiceRequest`, and `0x8f` is the first byte of a varint length. The fake records every request that the process transport receives, whatever its host (`tests/support/fakes/http.py`, `vetted_handler`), so an export of a finished test lands in the `sent` list of the running test.

`reset_tracer` (`src/devops_cli/telemetry/tracer.py:1669`) drops the tracer at the end of each test, and `OTelTelemetryClient.shutdown()` (`src/devops_cli/telemetry/tracer.py:1557`) is meant to stop it. It does not stop it:

- `export_encoded` (`src/devops_cli/telemetry/tracer.py:1472`) checks `enabled` only, so a dropped client still posts. The exporter closes its client at shutdown, and the next export builds a new one through `devops_cli.http.entry`, which takes the transport installed at that moment.
- `SeamSpanExporter.export` (`src/devops_cli/telemetry/library_spans.py:66`) calls `get_tracer()` at export time, so a batch that a dropped tracer's provider still holds is exported by the tracer of the running test.

Both drains are bounded (`DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS` and `DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS` in `src/devops_cli/config/defaults.py:577`), so a thread that outlives its test exports after the drop.

## Goals

- A tracer that a test dropped sends nothing, whatever thread of the finished test still runs.
- A batch is exported by the tracer that owns it.
- The flush that a command needs at exit still sends.

## Non-Goals

- No change to `tests/support/fakes/github.py` or to `tests/crypto/test_ssh.py`.
- No change to the bounds of the drain, and no new thread.
- No change to what a running command exports.

## Decisions

### A closed client sends nothing

`OTelTelemetryClient` gains a closed state. `shutdown()` flushes what the client holds, sets the state, then shuts the executor and the providers down and closes the exporter. `export_encoded`, `_queue_export`, `export_log_record` and `flush` return before they send or queue when the state is set.

The order matters. The process registers `shutdown_tracer` with `atexit` (`src/devops_cli/telemetry/tracer.py:1811`), and a command that ends must still deliver the batch that it holds. The flush therefore runs before the state is set. After it, the providers shut down; their final flush calls `export_encoded`, which refuses, so the shutdown sends nothing twice.

A thread that outlives the test reaches the same refusal: the periodic metric export thread, a batch worker and a library-span batch all end in `export_encoded` or `_queue_export` of the dropped client. `_queue_export` refuses before it takes an export slot and before `_get_executor()` builds an executor, so a tick after the close starts no thread.

### The span exporter holds its tracer

`SeamSpanExporter.__init__` takes the tracer, and `export` sends through it. `library_span_processor()` (`src/devops_cli/telemetry/library_spans.py:126`) passes `get_tracer()`, which is the tracer that builds the provider of the seam.

A batch of a dropped provider then reaches its own closed client, which sends nothing. The alternative, resolving `get_tracer()` per export, gives the batch to the tracer of whichever test runs next, and that tracer sends it through the fake of that test.

`_ClientSpanExporter` and `_ClientLogExporter` (`src/devops_cli/telemetry/tracer.py:884`, `src/devops_cli/telemetry/tracer.py:1068`) already hold their client, so they need no change. The closed state covers them.

`reset_tracer` flushes the library spans before it drops the tracer (`src/devops_cli/telemetry/tracer.py:1680`). That flush stays, and its reason changes: the library provider now exports through the tracer that owns it, so the flush must run before that client closes. The comment above it and the docstrings of `library_spans.py` state the new rule.

### The check is three cases in the shutdown suite

`tests/telemetry/test_telemetry_shutdown_sync.py` already holds the rule that a log record emitted after `reset_tracer` must not build a new tracer. The new cases sit there:

- A client that a reset dropped sends no export for a trace batch.
- A `SeamSpanExporter` that a dropped tracer owns sends no batch.
- A client that holds a metric batch sends it before it closes.

The two export cases use the `github_api` fake as the transport and assert that it recorded no request, so they run offline and fail on the base: the probes of the proposal recorded `['POST http://127.0.0.1:<port>/v1/traces']` for each.

## Risks

- A command that calls `shutdown()` and then exports loses that export. The process calls `shutdown_tracer` only from `atexit`, and the tests call `reset_tracer` only at a boundary, so no path exports after a shutdown.
- A library span that ends after the provider is dropped is lost. It was already lost to the test that recorded it, and it can no longer reach another test.

## Rejected alternatives

- **Clear `github_api.sent` in the `github_api` fixture.** The fixture builds a new `GitHubApiFake` for each test (`tests/support/fakes/github.py:504`), so `sent` is empty when the test starts. The leaked request arrives during the test, after any clear: the probe of the proposal recorded the export in a fake that was empty at the start of the case.
- **Read a slice of `sent`, or filter it by path, in `tests/crypto/test_ssh.py`.** The binary body still enters the list, and every other test that reads `sent` stays exposed. #8599 records the same late export in the fake of `tests/tf/test_converge.py`, with `[<Request('PO.../v1/traces')>] == []`.
- **Make the fake record or answer only `api.github.com`.** The fake answers every request that the process transport receives (`tests/support/fakes/http.py`, `vetted_handler`), and the transport is process-wide. A host filter would answer a request that is not GitHub's with a GitHub answer or with none, which hides the sender's defect instead of stopping it; the record of the fake is what names the leak in #8599.
- **Wait longer in the drain.** `DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS` is 50 and `DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS` is 1.0 (`src/devops_cli/config/defaults.py:577`), and a collector that hangs would hold a test's teardown for the whole bound. The closed state stops the export without a wait.
