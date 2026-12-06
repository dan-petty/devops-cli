# Tasks: #8495

## 1. A dropped tracer sends nothing (behavior)

- [x] 1.1 Add the failing cases to `tests/telemetry/test_telemetry_shutdown_sync.py`. With the `github_api` fake installed and `config(telemetry={"enabled": True})`: take `get_tracer()`, call `reset_tracer()`, then call `export_encoded(OtlpSignal.TRACES, b"\x0a\x8f\x01\x00", PROTOBUF_CONTENT_TYPE)` on the dropped client, and assert that `github_api.requested` is empty. Build a `SeamSpanExporter` for a tracer, call `reset_tracer()`, export one span that a fresh `opentelemetry.sdk.trace.TracerProvider` ended, and assert that `github_api.requested` is empty. Add the case that a client which recorded one gauge with `record_gauge` posts it to `/v1/metrics` before it closes. Import no private name.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_shutdown_sync.py`
- [x] 1.2 Give `OTelTelemetryClient` in `src/devops_cli/telemetry/tracer.py` a closed state that `shutdown()` sets after it flushes the client and before it shuts the executor and the providers down. Return early from `export_encoded`, `_queue_export`, `export_log_record` and `flush` when the state is set, and state the rule in their docstrings.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_shutdown_sync.py`
- [x] 1.3 Give `SeamSpanExporter` in `src/devops_cli/telemetry/library_spans.py` the tracer that owns it: take it in `__init__`, export through it, and pass `get_tracer()` from `library_span_processor()`. State the rule in the module docstring and in the class docstring, and correct the comment above `_flush_library_spans` in `reset_tracer` (`src/devops_cli/telemetry/tracer.py:1680`) so that it gives the new reason for the flush before the drop.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_shutdown_sync.py tests/telemetry/test_library_spans.py tests/telemetry/test_telemetry_logfire.py`
- [x] 1.4 Run the suites of the area and the case of the issue.
  Verification: `$ uv run pytest -n 4 tests/telemetry tests/crypto/test_ssh.py`
- [x] 1.5 Run the lint target of the repository.
  Verification: `$ make lint`

## Workflow follow-up

- #8599 records the same late export in the fake of `tests/tf/test_converge.py`. The fix of this change stops it for every fake, and a comment on that issue says so.
- #8497 records the same failure of the register case. This change closes it too.
- Pending an agent: run `uv run pytest -n 4 tests/telemetry/test_telemetry_shutdown_sync.py tests/crypto/test_ssh.py` on `main` after the merge and post the pass count in one comment on #8495.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
