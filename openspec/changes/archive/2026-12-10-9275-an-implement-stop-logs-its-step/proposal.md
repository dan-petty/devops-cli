# Proposal: an implement stop logs its step, error and reason

## Why
Issue #9275. When an implement run stops, the Job log holds only `Failure class <class>. Action left: <action>.` (`RunReport.stop`, `roadmap/implement/implement_report.py`). The result line of the Service holds the class, but no step and no error type. Only the comment on the GitHub issue holds the cause, so no Loki query can group the stops by cause. In the 7 d to 2026-12-09T21:05Z, 54 implement stops had no cause in Loki. `_error_stop` (`implement_phases.py`) puts the type of the error only into the reason text, and `StopFacts.step` holds the display text of the step (`pull request`), which the result line writes as `other`.

## What Changes
- `ImplementStep` (`roadmap/stores/store.py`) is the enum of the step keys: `rebase`, `agent`, `push`, `pull_request` and `ready`. `StopFacts.step` holds the key, and `RunReport.stop` shows the name of `implement_step_names` in the comments and in `implement.stopped`, as before.
- `StopFacts` gets the field `error`: the class name of the exception of the stop. `_error_stop` sets it, so the rebase, the agent and the publish handlers give it.
- `RunReport.stop` writes one Job line with the class, the action left, the step key, the check, the error and the masked reason. The reason is its first line, cut to `CONST_ROADMAP_IMPLEMENT_TRACE_REASON_CHARS` (300) characters.
- The record keeps the step key in `implement.stop_step` and the error in `implement.stop_error`. Each site that clears `implement.stopped` clears them too.
- The Service writes `step=<key>` and `error=<class>` on the `stopped` result line of implement, and `none` for a stop that the runner did not record. The `stopped` line of the watch row writes `step=pull_request` and `error=none`. The line holds no reason text.
- The implement row of `JOB_RESULTS` names the two fields, and `docs/roadmap/job-success.md` is generated again. The Job log and the result line are observable output, so the change has a delta.

## Capabilities
- Modified: `roadmap-implement-job/stops` (ADDED requirements).

## Impact
Each implement stop gives its cause in Loki. `sum by (step, error)` over the `stopped` result lines groups the stops by cause. The Job line still starts with `Failure class`, so the query `|= "Failure class"` still finds it.

## Acceptance criteria
The acceptance criteria of #9275, word for word:

- A test calls `ImplementReport.stop` with a `StopFacts` that holds a step, a check and a reason with a secret in it. The test proves that the Job output line holds the step key, the check name and the reason, that the secret is masked, and that the reason is cut to the cap.
- A test sends a `PublishRefusedError` through the publish handler of `implement_phases.py`. The test proves that the stop line holds `PublishRefusedError` and the step key `push`.
- A test proves that the implement result line holds `step=pull_request` (the key, not `pull request` or `other`) and `error=<exception class>`, and holds no reason text.
- A test proves that a stop that the runner did not record writes `step=none` and `error=none`.
- Live check after the release and the Service sync. Use an instant at least 24 h after the rollout, with a 24 h window that holds at least 1 implement stop: `sum(count_over_time({namespace="devops", container="service"} |= "roadmap job result: job=implement" |= "result=stopped" [24h]))` returns 1 or more. If it returns 0, move the instant until a stop occurs. Then:
  - `sum(count_over_time({service_name="devops-cli-job"} |= "Failure class" != "Reason:" [24h]))` returns no value or 0. Change `Failure class` and `Reason:` to the words of the stop line that the plan picks.
  - `sum(count_over_time({namespace="devops", container="service"} |= "roadmap job result: job=implement" |= "result=stopped" != " step=" [24h]))` returns no value or 0.
  - `sum by (step) (count_over_time({namespace="devops", container="service"} |= "roadmap job result: job=implement" |= "result=stopped" | regexp " step=(?P<step>[a-z_]+) " | step != "" [24h]))` returns at least 1 series. The filter `step != ""` is necessary: without it, a line with no `step=` field gives a series with an empty `step` label, and the query returns 1 series before the fix (52 lines on 2026-12-09).

The class name in the issue is `ImplementReport`; the class in the code is `RunReport`. The stop line keeps the words `Failure class` and `Reason:`, so the live queries need no change.

## Feasibility
- Read at origin/main 69f7238d3: `RunReport.stop` prints only `implement_failure_trace`; `StopFacts` has no error field; `_error_stop` puts `type(exc).__name__` only in the reason; the `log_job_result` call of `implement_submit.py` passes only the tool names; `job_result.py` allows names only on the line.
- The watch row also writes `stopped` lines of implement (`WATCH_STOP`), so the live check counts them, and the change adds the fields there too.
- The issue gives the Loki counts of 2026-12-09.

## Existing Tool Considered
Python logging and `log_job_result` already write both lines. No open tool covers the stop facts of this job, so the change extends them. It deletes the free display text of `StopFacts.step` and the `safe_text` of the step in `read_implement_outcome`, because an enum cannot hold that text. The written cost to build: about 40,000 tokens and 2 hours.

This change fits one pull request.
