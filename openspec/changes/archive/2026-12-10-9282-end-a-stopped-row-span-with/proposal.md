# Proposal: #9282

## Why

Issue #9282. When the roadmap Service stops, for example at a rollout, a row in progress ends with `ServiceStoppingError`. The round is not at fault: the row loop counts the row as `result=stopped`, and the span `service.job <repo>` records the stop with no error status. The span `service.row <name>` of the same round ended with `STATUS_CODE_ERROR`, `error=true` and `otel.status_code=ERROR`, because `Tracer.span` sets an error for each exception whose exit code is not 0. From 2026-12-03 to 2026-12-09, 37 stopped row spans had status error, and none had another status.

## What Changes

- `work_span` in `src/devops_cli/roadmap/work_span.py` catches a stop of the Service in the block of the span, sets `service.result="stopped"`, lets the span end with no error status, and raises the same error after the span ends. Thus the caller still gets the stop. `_row_span` and the refine item spans of #9266 use it.
- A row that fails for a different cause keeps `STATUS_CODE_ERROR` and `service.result="error"`.
- The span status is observable, so the change carries a delta for `roadmap-service-spans`.
- This change fits one pull request. The same pull request delivers #9266 and #9281, because the three items change the same files.

## Acceptance criteria

- A new test in `tests/roadmap/test_roadmap_run_job_rows.py` makes a due row raise `ServiceStoppingError`. The test checks that the `service.row` span has a status code that is not `STATUS_CODE_ERROR`, has `service.result="stopped"` and has no `error=true` attribute. The test fails on c0dfb56cd and passes with the fix.
- The test also checks that the caller still gets the stop: `run_due_jobs` raises an error for which `ended_by_stop` is true.
- `test_a_failed_row_span_has_status_error` passes with no change. A real failure still gives `STATUS_CODE_ERROR`.
- After the release is live on `roadmap-service`, start a window when the last pod of the old release ends. An old pod can drain for 12 minutes (`terminationGracePeriodSeconds: 720` in `k8s/devops/roadmap-service/deployment.yaml:48`), and its spans come from the old code. Extend the window until TraceQL `{ name =~ "service.row.*" && span.service.result = "stopped" }` returns at least 1 span. This proves that a stop occurred in the window. Before the fix, 37 such spans came in 6.7 days, so 48 h is usually enough. In that window:
  - TraceQL `{ name =~ "service.row.*" && status = error && span.service.result = "stopped" }` returns 0 spans.
  - The `service.row` spans with `service.result="stopped"` have no attribute `error=true`.

## Capabilities

- Modified: `roadmap-service-spans` (the requirement "Error status on a failed row").

## Impact

A Tempo search with `status = error`, the Grafana trace views, the waterfall of `devops telemetry` and the series `traces_spanmetrics_calls_total{status_code="STATUS_CODE_ERROR"}` no longer count a routine rollout stop as a row error. The job counters already use `result=stopped`, and no alert reads the error status of span metrics.

## Feasibility

At `origin/main` 8c312e6b2, the new test of task 1.1 failed: the `service.row intake` span of a row that raised `stop_before("the intake")` had `STATUS_CODE_ERROR`, `error=true` and `otel.status_code=ERROR`, and `ended_by_stop` of the raised `RoadmapRunError` was true. `ServiceStoppingError` keeps the exit code 1 of `DevOpsCLIError` (`src/devops_cli/exceptions/base.py`).

## Existing Tool Considered

The OpenTelemetry Python SDK, which devops-cli already uses, gives the span status. It sets the status from the exception, so it cannot tell a stop from a failure. The change is a control flow change in the project context manager and adds no library. It deletes the re-raise inside the span of `_row_span`.
