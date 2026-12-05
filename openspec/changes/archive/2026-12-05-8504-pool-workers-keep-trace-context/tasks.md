# Tasks

## 1. Pool workers and helper threads keep the trace context

Kind: behavior.

- [x] 1.1 Add the tests: the spans of the argo fleet sync, of the domain lookup batch and of the Ollama prewarm thread have the caller's span as parent, the span of the log stream reader has no parent, and a failed image pins or catalog render stops the queued renders. Change the two thread tests of `test_trace_propagation.py` to `threading.Thread(context=...)`.
  - Verification: `$ uv run pytest -n 4 tests/argo/test_argo_fleet.py tests/security/test_vulnerability_lookup.py tests/ai/client/test_ai_client_security.py tests/ui/test_ui_shutdown.py tests/k8s/test_image_pins.py tests/k8s/test_k8s_catalog.py tests/telemetry/test_trace_propagation.py`
- [x] 1.2 Change the 11 plain pools to `ContextPropagatingThreadPoolExecutor`, delete `ContextPropagatingThread`, give the Ollama prewarm thread `context=contextvars.copy_context()` and the log stream reader `context=contextvars.Context()`, and add `map_stopping_at_failure` for the image pins and catalog renders.
  - Verification: `$ uv run pytest -n 4 tests/argo tests/security/test_vulnerability_lookup.py tests/ai/client tests/ui tests/k8s tests/telemetry`

## 2. The ban on a plain pool

Kind: lint.

- [x] 2.1 Add `concurrent.futures.ThreadPoolExecutor` and `concurrent.futures.thread.ThreadPoolExecutor` to the Ruff `banned-api` table, and put `# noqa: TID251` with a reason on each plain pool that stays in `src` and `tests`. The `RecordingPool` spies subclass `ContextPropagatingThreadPoolExecutor`.
  - Verification: `$ uv run ruff check .`

## 3. Documents

Kind: documents.

- [x] 3.1 Add the thread rule to `ARCHITECTURE.md`, section 7, item 1.
  - Verification: `$ uv run devops docs check`
