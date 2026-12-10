# Design

## Decisions

- **Option 1 of the issue: a local catch of the stop.** `work_span` keeps the stop in a local variable, leaves the `with trace_span(...)` block normally and raises the same error after the block. `Tracer.span` then sees no exception and ends the span with status OK, as the `service.job` span of `src/devops_cli/server/service.py` does.
- **The stop path is in the helper of #9266.** The refine item spans of #9266 also end on a stop (the drain wait of the request budget raises in an item), so the row span and the item span share `work_span`.

## Rejected alternatives

- **A call to `span.set_status("OK")` before the re-raise.** `Tracer.span` then still calls `handle.set_status("ERROR", ...)` for the exit code 1 of the stop. The SDK keeps the OK status, but `SpanHandle.set_status` writes `error=true` and `otel.status_code=ERROR` (`src/devops_cli/telemetry/tracer.py`, `SpanHandle.set_status`).
- **Option 2 of the issue: a predicate parameter on `trace_span` and `Tracer.span`.** It changes the tracer that each command uses, for one caller. #9220 can choose it for the verdict exit codes.
