# Proposal: #8504

## Why

A task in a plain `concurrent.futures.ThreadPoolExecutor` starts with an empty context. Its spans become new trace roots, and the context variables do not reach the worker: the request priority scope, `_ATTEMPT_CONTEXT` and the LLM call observers that `SpendCap` uses. The project has `ContextPropagatingThreadPoolExecutor`, which runs each task in `contextvars.copy_context()`, but 11 pools in 8 files of `src` still use the plain class. A `threading.Thread` takes its context from `sys.flags.thread_inherit_context`, which is 0 on this build and 1 on a free-threaded build, so a thread that does not state its context behaves in two ways.

An image pins or catalog render that fails also does not stop the queued renders. `Executor.map` cancels the queued futures only when its iterator reaches the failed result in input order, so the queued renders go on while an earlier render still runs.

## What Changes

- The 11 plain pools of `argo/fleet.py`, `security/vulnerability_lookup.py`, `k8s/image_pins.py` (3), `k8s/catalog.py`, `ai/benchmark/runner.py` (2), `ai/benchmark/embedding_runner.py`, `roadmap/project_review/openspec_read.py` and `commands/ai.py` use `ContextPropagatingThreadPoolExecutor`. Their spans become children of the caller's span.
- `ContextPropagatingThread` is deleted. The Ollama prewarm thread passes `context=contextvars.copy_context()`. The producer thread of `LogPane.start_stream` passes `context=contextvars.Context()`: it polls until the dashboard exits, so each poll stays its own short trace.
- Ruff rule `TID251` bans `concurrent.futures.ThreadPoolExecutor` and `concurrent.futures.thread.ThreadPoolExecutor`. A plain pool that stays carries `# noqa: TID251` and the reason on the line above. No per-file ignore names `TID251`.
- The renders of `image_pins` and `catalog` run through `map_stopping_at_failure`: the first render that fails cancels the queued renders.
- `ARCHITECTURE.md`, section 7, item 1, states the thread rule.
- Spans of the pool workers are observable, so the change has a spec delta in `command-telemetry` and `k8s-render-workers`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: a span that a pool worker or a helper thread opens is a child of the span of the caller.
- `k8s-render-workers`: a failed render stops the queued renders.

## Impact

- `src/devops_cli/` of the 8 files above, `ai/client/ollama.py`, `ui/widgets.py`, `telemetry/tracer.py`, `telemetry/__init__.py` and `k8s/workers.py`; `pyproject.toml` (the two bans); `ARCHITECTURE.md`.
- Each plain pool that the tests use carries `# noqa: TID251` and a reason. `RecordingPool` of the image pins and catalog tests subclasses `ContextPropagatingThreadPoolExecutor`.
- The `_ATTEMPT_CONTEXT` and the LLM call observers now count the work of pool workers.
- A worker that copies a context from code under `anyio.run` must not call code that detects the async library (sniffio, `anyio.from_thread`).
- `ai/gateway_bench.py` keeps the plain pool: its source runs in a container that has only the standard library. `ai/review/pool.py`, `ai/tools/__init__.py`, `docs/generator.py` and `k8s/app_render.py` keep a plain pool until #8513, #8512 and #7907 delete it.

## Feasibility

- `git grep -n "ThreadPoolExecutor" -- src` on `origin/main` shows each site of the issue. `devops ci` and `src/devops_cli/ci/` (deleted by #8578) hold none.
- On Python 3.14.10, `ThreadPoolExecutor(context=...)` raises `TypeError`, and only `threading.Thread` takes `context=`.
- The new tests fail on the base: the spans of the argo fleet, of the vulnerability lookup batch, and of the Ollama prewarm thread have no parent, and the render of the 10th application runs after the first failure.

## Existing Tool Considered

The Python 3.14 standard library: `contextvars.copy_context()`, `threading.Thread(context=...)` and the existing subclass. The Ruff `TID251` rule stops a new plain pool, and the change adds no dependency. `opentelemetry-instrumentation-threading` is rejected: it carries only the OpenTelemetry context, and it patches `Thread.start` for the whole process. A flag `-X thread_inherit_context` is rejected: a console-script entry point cannot set it, and a reused pool worker would get the stale context of the task that started it.
