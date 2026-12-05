# Design

## Decisions

- **One pool class, banned alternative.** `ContextPropagatingThreadPoolExecutor` copies the context on the submitting thread, in `submit`, so each task runs in the context of its caller. A module imports it as `ThreadPoolExecutor`, so the other pool lines and the test spies keep their name. Ruff does not flag the alias.
- **`threading.Thread(context=...)` states its context.** `contextvars.copy_context()` serves the caller, and `contextvars.Context()` starts empty. The default comes from `sys.flags.thread_inherit_context`, so no thread relies on it. The Ollama prewarm thread serves the caller. The log stream reader starts with an empty context: it polls every 0.1 s until the dashboard exits, so a copied context would put every poll under the command span and grow one trace without an end. Each poll is its own short trace, as before.
- **No `ContextPropagatingThread`.** The class had no user in `src`, and `threading.Thread` takes `context=` itself.
- **Plain pools that stay.** A `# noqa: TID251` with a reason on the line above is the only exception, because a per-file ignore also turns off the `time.sleep` and `socket.inet_*` bans of the file.
- **A failed render stops the queue.** `map_stopping_at_failure(pool, function, items)` submits each item, waits with `as_completed`, and on the first error cancels each future that has not started, then raises. It returns the results in input order. The pool of `resolve_image_pins` stays on `Executor.map`: `resolve_image` returns a failure as a result and raises none.

## Rejected alternatives

- **`opentelemetry-instrumentation-threading`.** It carries only the OpenTelemetry context and patches `Thread.start` for the whole process.
- **`-X thread_inherit_context`.** A console-script entry point cannot set it. A reused pool worker would also get the stale context of the task that started the worker.
- **`ThreadPoolExecutor(context=...)`.** It raises `TypeError` on Python 3.14.10.
