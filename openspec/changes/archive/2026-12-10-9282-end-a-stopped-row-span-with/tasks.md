# Tasks

## 1. A stopped row span has no error status

Kind: behavior. Changes: `tests/roadmap/test_roadmap_run_job_rows.py`, `src/devops_cli/roadmap/work_span.py`, `src/devops_cli/roadmap/run.py`.

- [x] 1.1 A test fails first: a due row that raises `stop_before("the intake")` ends its `service.row intake` span with no error status and `service.result="stopped"`, and `run_due_jobs` raises an error for which `ended_by_stop` is true. `test_a_failed_row_span_has_status_error` stays as it is.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_job_rows.py`
- [x] 1.2 `work_span` catches the stop in the span, ends the span with no error status and raises the stop after the span. `_row_span` uses it.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_run_job_rows.py tests/roadmap/refine/test_roadmap_refine_round.py`

## Workflow follow-up

- Pending an agent: the TraceQL search `{ name =~ "service.row.*" && status = error && span.service.result = "stopped" }` returns 0 spans, and no `service.row` span with `service.result="stopped"` holds `error=true`. Search a window that starts when the last pod of the old release on roadmap-service ends (terminationGracePeriodSeconds 720), after the release with the fix is live. Extend the window until `{ name =~ "service.row.*" && span.service.result = "stopped" }` returns at least 1 span, about 48 h. The review agent posts the counts in one comment on #9282.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
