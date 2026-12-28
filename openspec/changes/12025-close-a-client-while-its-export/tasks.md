# Tasks

## 1. Start and stop the periodic export thread under one lock

Kind: behavior. Reads: `src/devops_cli/telemetry/tracer.py`, `tests/telemetry/test_periodic_metric_export.py`, `tests/telemetry/test_telemetry_shutdown_sync.py`, `tests/support/waits.py`, `tests/support/fakes/otlp.py`. Changes: `tests/telemetry/test_periodic_metric_export.py`, `src/devops_cli/telemetry/tracer.py`.

- [ ] 1.1 Write the failing tests first in `tests/telemetry/test_periodic_metric_export.py`. Add three tests, one for each scenario of the spec delta.
  - Test `test_shutdown_while_the_export_thread_starts` follows the steps to reproduce of #12025. Set `monkeypatch.setenv("OTEL_METRIC_EXPORT_INTERVAL", "10")` as the other tests of the file do, then replace `threading.Thread.start` with a function that, for the thread whose `name` is `"devops-otel-metrics"` only, sets an `entered` event, waits on a `release` event with `THREAD_HANDOFF_BOUND_SECONDS` from `tests/support/waits.py` and asserts that the wait returned `True` before it calls the replaced `start`; for every other thread it calls the replaced `start` at once. Make a client with `FakeCollector().client()` (or `OTelTelemetryClient(enabled=True, exporter=FakeCollector())`), record the first metric in a second thread (`client.increment_counter(AI_TOKENS_TOTAL.name, 1.0, attributes=_TOKENS)`), wait for `entered` with `THREAD_HANDOFF_BOUND_SECONDS`, start a third thread that calls `client.shutdown()` and records any `BaseException` it raises in a list, wait a short window with a comment and assert that the `shutdown` thread is still alive (a wait that checks that nothing happens yet, so it keeps a short window of its own), then set `release` and join the metric thread and the `shutdown` thread with `THREAD_HANDOFF_BOUND_SECONDS`. Assert the recorded exceptions are empty, that `client._periodic_export` is `None`, and that no thread named `"devops-otel-metrics"` is alive in `threading.enumerate()`.
  - Test `test_a_metric_of_a_closed_client_starts_no_export_thread`: make a client with `FakeCollector().client()`, call `client.shutdown()`, then call `client.increment_counter(AI_TOKENS_TOTAL.name, 1.0, attributes=_TOKENS)`. Assert that `client._periodic_export` is `None` and that no thread named `"devops-otel-metrics"` is alive.
  - Keep the `monkeypatch` fixture for `threading.Thread.start` so that it is restored after the test. Give each test a docstring that says what it proves, as the tests of the file do.
  - On the base, the first test fails with `RuntimeError('cannot join thread before it is started')` in the recorded exceptions, and the second fails because `client._periodic_export` holds `<Thread(devops-otel-metrics, ...)>`. Run `uv run python` on a heredoc with the steps of the first test to see the same failure before you write it.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_periodic_metric_export.py` (the two new tests fail before 1.2 and pass after)
- [ ] 1.2 Change `OTelTelemetryClient` in `src/devops_cli/telemetry/tracer.py` as the design `D1` and `D2` say. Add `self._periodic_export_lock = threading.Lock()` and `self._periodic_export_closed = False` beside `_periodic_export` and `_periodic_export_stop` in `__init__`. In `_start_periodic_export`, take `_periodic_export_lock`, return without a thread when `self._closed` or `self._periodic_export_closed` is true, else build the thread, call `start()`, store it in `self._periodic_export`, and release the lock. In `_stop_periodic_export`, take the same lock, set `self._periodic_export_closed = True`, set `_periodic_export_stop`, and take the thread out of `_periodic_export` leaving it `None`; release the lock before `join`, and keep the `None` and `threading.current_thread()` checks. Update the docstrings of both methods to say that one lock guards the start, the store and the stop, and that a closed client starts no export thread. Do not change `_ensure_meter`, `flush`, the order of `shutdown`, `_shutdown_meter_provider`, the exporters or the SDK reader.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_periodic_metric_export.py tests/telemetry/test_telemetry_shutdown_sync.py tests/telemetry/test_flush_deadline.py`
  - Verification: `$ uv run ruff check src/devops_cli/telemetry/tracer.py tests/telemetry/test_periodic_metric_export.py`
  - Verification: `$ uv run mypy src/devops_cli/telemetry/tracer.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/12025-close-a-client-while-its-export/.openspec.yaml`. Changes: none.

- [ ] 2.1 Run the telemetry test folder, so that a thread of the client that another test leaves behind cannot fail it.
  - Verification: `$ uv run pytest -n 4 tests/telemetry`
- [ ] 2.2 Prove that the change folder and the specs are valid. Both commands pass on the base too.
  - Verification (regression guard): `$ uv run devops openspec validate 12025-close-a-client-while-its-export --strict && uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12025-close-a-client-while-its-export` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/telemetry/test_periodic_metric_export.py` on `origin/main` and post in one comment on #12025 that the two tests of the race and of the closed client pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
