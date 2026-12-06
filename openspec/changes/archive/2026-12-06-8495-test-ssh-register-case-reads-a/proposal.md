# Proposal: #8495

## Why

The case `test_register_titles_a_key_with_its_own_prefix_or_with_the_prefix_of_the_project[id_ed25519-20260801-devops-cli-id_ed25519-20260801]` of `tests/crypto/test_ssh.py` reads each request that `github_api.sent` holds as UTF-8 JSON (`tests/crypto/test_ssh.py:918`). In shard 5 of run 47395558257, one recorded request held a binary body, and `json.loads` raised `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x8f in position 1`. The register command worked. The failure is a leak of a request from a finished test into the fake of this test.

The binary body is an OTLP export request. The first byte `0x0a` is field 1 of `ExportTraceServiceRequest`, and `0x8f` at position 1 is the first byte of the length of its `ResourceSpans` message. A probe of this checkout records `POST http://127.0.0.1:<port>/v1/traces` with the body `b'\n\xb9\x02\n\xd7\x01'` (`## Feasibility`).

`OTelTelemetryClient` keeps sending after `shutdown()`, the call that `reset_tracer` makes at the end of each test (`src/devops_cli/telemetry/tracer.py:1557`, `src/devops_cli/telemetry/tracer.py:1685`). Two holes cause the leak:

- `export_encoded`, `_queue_export` and `export_log_record` check only `enabled` (`src/devops_cli/telemetry/tracer.py:1472`, `src/devops_cli/telemetry/tracer.py:1491`, `src/devops_cli/telemetry/tracer.py:1244`). A dropped client therefore builds a new HTTP client through `devops_cli.http.entry` at the moment of the export. That client takes the transport installed then, which is the fake of whichever test runs.
- `SeamSpanExporter.export` resolves `get_tracer()` at export time (`src/devops_cli/telemetry/library_spans.py:66`). A batch that a dropped tracer's provider still holds is therefore exported by the tracer of the running test, through that test's fake.

`reset_tracer` drops the tracer before it shuts it down (`src/devops_cli/telemetry/tracer.py:1683`). The drain of `shutdown()` is bounded (`DEFAULT_OTEL_DRAIN_TIMEOUT_SECONDS`, `DEFAULT_OTEL_SHUTDOWN_TIMEOUT_MS` in `src/devops_cli/config/defaults.py:577`), so a thread that outlives its test can export after the drop.

## What Changes

- `src/devops_cli/telemetry/tracer.py`: `OTelTelemetryClient` records that `shutdown()` closed it. `shutdown()` flushes what the client holds, then closes it, then closes the executor and the providers. `export_encoded`, `_queue_export`, `export_log_record` and `flush` send nothing and queue nothing once the client is closed. The docstrings state the rule.
- `src/devops_cli/telemetry/library_spans.py`: `SeamSpanExporter` holds the tracer that owns it, and `library_span_processor()` gives it `get_tracer()`. A batch of a dropped provider is therefore exported by its own closed tracer, which sends nothing.
- `tests/telemetry/test_telemetry_shutdown_sync.py`: three cases. A closed client sends no export. A batch of a provider that a dropped tracer owned sends no export. The flush before the close still sends.
- `tests/crypto/test_ssh.py` and `tests/support/fakes/github.py` stay as they are. The register case reads the requests that GitHub was asked for, and it reads them correctly once no other request reaches its fake.

The capability `otlp-export` gains two requirements, because a collector observes the change: after a tracer shuts down, it receives no export from that tracer, and the batch of a provider goes out through the tracer that owns it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `otlp-export`: ADDS the requirements "A shut-down tracer sends no export" and "A span batch is exported by the tracer that owns it", so a collector receives no export from a tracer that a test dropped, and the batch of a provider goes out through the tracer that owns it.

## Impact

- `src/devops_cli/telemetry/tracer.py` and `src/devops_cli/telemetry/library_spans.py`.
- `tests/telemetry/test_telemetry_shutdown_sync.py`, with the suites of `tests/telemetry/` and `tests/crypto/test_ssh.py` as its check.
- No document changes: `docs/TELEMETRY.md` says that a command flushes its metric batch when it finishes (`shutdown()`), which stays true.
- One pull request: the change touches two source modules and one test module, and the plan of the tasks fits one group of behavior work.

## Feasibility

The premise holds against this checkout (Python 3.14.10, `pytest 9.2.0`, `openspec 2.3.0`). Two probe cases, run with `uv run pytest <probe file> -n 0 -p no:randomly`, put the `github_api` fake in place and then export through a tracer that `reset_tracer` dropped:

- `tracer.export_encoded(OtlpSignal.TRACES, b"\x0a\x8f\x01\x00", PROTOBUF_CONTENT_TYPE)` on the dropped client returned `False` and recorded `['POST http://127.0.0.1:<port>/v1/traces']`. The base sends.
- `SeamSpanExporter().export([<one ended span>])` on the base recorded `['POST http://127.0.0.1:<port>/v1/traces']` with the body `b'\n\xb9\x02\n\xd7\x01'`. That is the shape of the failing body, `0x0a` then a length varint.
- With the two source changes of this proposal applied and the same two probe cases, both recorded `[]`, and `uv run pytest -n 4` of `tests/telemetry/` (`test_telemetry_shutdown_sync.py`, `test_otlp_export.py`, `test_library_spans.py`, `test_periodic_metric_export.py`, `test_export_queue.py`, `test_sigterm_export.py`, `test_telemetry_logfire.py`, `test_telemetry.py`, `test_telemetry_logging_bridge.py`, `test_telemetry_collector_export.py`) passed 126 cases.

The clear of the fake's `sent` list that the proposed design of the issue body names does not fix the case. The `github_api` fixture builds a new `GitHubApiFake` for each test (`tests/support/fakes/github.py:504`), so `sent` is empty when a test starts, and a request that arrives during the test is recorded after any clear. The plan fixes the export, not the list.

The same late export reaches the fake of `tests/tf/test_converge.py`, as #8599 records with `[<Request('PO.../v1/traces')>] == []`. This change stops it at its source for every fake.

## Existing Tool Considered

`pytest` (`https://github.com/pytest-dev/pytest`, MIT, maintained) is the tool of the alternatives check of the issue, and it stays in use. The change adds no library and no custom harness: the two probe cases use the `github_api` fixture and the public API of the tracer.

The OpenTelemetry SDK (`opentelemetry-sdk`, Apache-2.0, maintained) already owns the batch workers and their shutdown. The change uses the SDK as it is and only gives its span exporter the tracer that owns it, so no worker is replaced and no thread is written.

The change deletes no code. `tests/support/fakes/github.py` and `tests/crypto/test_ssh.py` keep the behavior that they have.
