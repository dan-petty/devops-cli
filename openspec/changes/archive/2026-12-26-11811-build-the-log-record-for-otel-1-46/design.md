# Design

## Decision

`LogRecord` reads the trace id, the span id and the trace flags from the span in its `context`. The bridge puts a `NonRecordingSpan` with the two ids into the current context and gives this context to `LogRecord`. When a log record has no id, the bridge gives no context, and `LogRecord` reads the current context itself, as before.

## Rejected alternatives

- **An upper limit for opentelemetry in `pyproject.toml`.** It keeps the deprecated call and stops the updates of logfire.
- **The new modules `opentelemetry.logs` and `opentelemetry.sdk.logs`.** They exist only from 1.46 on, so the lock file must move in the same change. In 1.46 the present modules `_logs` still work and give a `DeprecationWarning`.
- **The update of `uv.lock` in this change.** Renovate updates logfire and opentelemetry as one group. The test configuration turns each warning into an error, so that update must also move to the new modules.
