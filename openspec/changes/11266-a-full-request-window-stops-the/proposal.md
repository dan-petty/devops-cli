# Proposal: #11266

## Why
A sweep of the roadmap Service waits in silence when a shared GitHub request window is full, and the Workflow deadline of 600 seconds then stops the sweep with exit code 143. The rows after the wait do not run, and the repository sweep lock stays held for the whole wait. `RequestWindows.admit` (`src/devops_cli/roadmap/shared_state.py:292`) waits with no limit and writes no log line, and the near-cap check of the sweep reads only the window of all requests, so a low-priority row still runs while the write-request window is full (#11266). 27 sweeps of dan-petty/devops-cli ended at the deadline between 2026-12-22 04:34 and 2026-12-24 06:50 UTC.

## What Changes
- `RequestWindows.remaining_ratio()` in `src/devops_cli/roadmap/shared_state.py` gives the smaller free part of the hourly window of all requests and the hourly window of the write (content) requests. The sweep reads that one number as its remaining ratio, so the near-cap skip of the 7 rows of `_LOW_PRIORITY_ROWS` (`src/devops_cli/roadmap/sweep.py:116`) also sees a full write window.
- `RequestScope` in `src/devops_cli/github/request_scope.py` carries an optional wait budget, and `request_scope(...)` takes `wait_limit_seconds` and puts a new budget in the scope. `run_sweep_for_repo` opens one scope of `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS` (60 s) for the orphan check and one for each row, so each GitHub request of a sweep row shares the budget of the row through the existing context, and no GitHub call gains an argument.
- `RequestWindows.admit` writes one WARNING log line when a wait for a shared window starts, because a sweep pod sends no INFO line of this logger. The line names the full window, the row and the expected seconds, and comes from the window that `_take` already found full. `_take` gives the full window name together with the seconds until it has room.
- `RequestWindows.admit` raises the new `RequestWindowWaitTimeout` (`src/devops_cli/exceptions/roadmap.py`) when the next wait slice would take the total seconds that the requests of the scope waited past the limit of its budget. Each request of the row charges the one budget of the row, so a row with two waiting requests waits at most 60 seconds in total. A scope with no wait limit, which is each scope that no sweep row opens, keeps the present wait with no limit.
- The budget remembers a refused wait. `raise_if_wait_refused()` in `src/devops_cli/github/request_scope.py` raises the timeout for a scope with such a budget. `admit` calls it before it takes a place, and `_execute_due_rows` (`src/devops_cli/roadmap/run.py`) calls it directly after the runner of a row returns. So a row whose handler kept the timeout, such as `onboard` or `watch`, sends no more requests and records no success.
- `STOP_THE_RUN` in `src/devops_cli/roadmap/stage/stage.py` gains `RequestWindowWaitTimeout`, so `write_each` and the row `open` end at the timeout and record no failed item. Without it, each of these rows catches the timeout as the failure of one item, tries the next item, and ends as failed. `write_each` logs the failures of earlier items that it holds before it raises an error of `STOP_THE_RUN`.
- `run_sweep_for_repo` catches `RequestWindowWaitTimeout` through the `RoadmapRunError` and its `ExceptionGroup` that `run_due_jobs` raises, records the row in the new `SweepResult.deferred` tuple, logs the deferral, and runs the rows after it. The deferred row is no failed row of the sweep and no failed round of its job.
- The result line of `devops roadmap sweep` in `src/devops_cli/commands/roadmap_jobs.py` names each deferred row.
- `MESSAGES.serve` gains the message of the wait line and of the timeout, `MESSAGES.roadmap` gains the line of a deferred row (`sweep_row_deferred`) and of an item that failed before the end of the run (`write_failed_before_stop`), and the command documentation is generated again.
- **BREAKING**: the result line of `devops roadmap sweep` gains `deferred=<names>`.

The behavior of a sweep row and of the shared request windows is observable, so the change carries a spec delta.

The change fits one pull request.

## Capabilities
- Modified: `roadmap-state/coordination` (the shared windows with the end of a wait, the wait log line, the wait limit of a request scope, the unchanged wait with no limit).
- Modified: `roadmap-sweep` (the smaller of the two shared windows, the deferred row, the check that ends a row after a refused wait, and the end of a row at the timeout of one item).
- Modified: `service-job-results` (a row that the request windows defer is held).

## Impact
A sweep row whose requests would wait more than 60 seconds in total for a shared GitHub request window now ends as deferred and the sweep goes on with the rows after it. A sweep near the cap of the write-request window now skips the low-priority rows, which it ran before. The wait of a job that is no sweep row, such as a stage Job, a router round or a webhook delivery, does not change. No manifest, time limit or setting changes.

## Feasibility
- `admit` waits with no limit today: the loop of `src/devops_cli/roadmap/shared_state.py:300` breaks only on a stop or on room in each window, and writes no log line.
- The sweep reads only the all-request window today: `_remaining_ratio` at `src/devops_cli/commands/roadmap_jobs.py:1629` divides `windows.limit - windows.spent()`, and `spent()` without `content=True` reads the hourly window of all requests (`src/devops_cli/roadmap/shared_state.py:328`).
- The request scope already reaches the global `admit` gate: `admit` reads `request_labels()` at `src/devops_cli/roadmap/shared_state.py:322`, and `run_due_jobs` opens `request_scope(row=row.name)` at `src/devops_cli/roadmap/run.py:2106`. `request_scope` keeps each field that it does not set (`src/devops_cli/github/request_scope.py:49`).
- `run_due_jobs` wraps the error of a row in a `RoadmapRunError` whose cause is an `ExceptionGroup` (`src/devops_cli/roadmap/run.py:2173`), and the sweep already walks that chain for `SharedStateUnavailableError` (`_shared_state_outage`, `src/devops_cli/roadmap/sweep.py:161`).
- The window that a wait is for has a name and a granularity: `limits` 5.8.0 gives `item.GRANULARITY.name` as `hour` or `minute` (checked with `uv run python -c "from limits import RateLimitItemPerHour, RateLimitItemPerMinute; print(RateLimitItemPerHour(400).GRANULARITY.name, RateLimitItemPerMinute(80).GRANULARITY.name)"`, which prints `hour minute`).
- An item write catches each `DevOpsCLIError` that is not in `STOP_THE_RUN` as the failure of that item (`write_each`, `src/devops_cli/roadmap/stage/stage.py:1764`), and `RoadmapRunError` is a `DevOpsCLIError`. The row `open` does the same (`src/devops_cli/roadmap/open_row.py:262`). A trial build with no change of the tuple gave `failed=('row implement of example/first',)` and one write for each item; with the change it gave `deferred=('implement',)`, no failed row and 1 write.
- A sweep pod sends an INFO record only for 4 named loggers (`_INFO_EVENT_LOGGERS`, `src/devops_cli/telemetry/logging_bridge.py:207`), and the logger of `shared_state` is not one of them. Its WARNING records do reach Loki.
- A REST request that only reads takes no place in the write window: `_take(content=False)` builds the windows of the all-request scope only (`src/devops_cli/roadmap/shared_state.py:258`). A GraphQL query of the session takes one today, which is a fault of its own (#11288).
- A handler inside a row can keep the timeout. A trial build of the plan with no check after the runner ran the real rows with a full write window. The row `onboard` gave `ran=('onboard',), deferred=()` and a success in `schedule.json` after a wait of 60 seconds, and 46 of its 47 writes were missing. The row `watch` went on with its REST fallback and gave `ran=('watch',)`.

**Premise verdict:** holds

## Existing Tool Considered
No open tool covers the need. The alternatives check recorded in the issue body (2026-12-24) ran 4 searches and found no maintained library that reads the smaller of the two GitHub rate windows and defers a sweep row with a log line; its sources name the general rate-limit glossary of MDN only. The move of a window is held by `limits` 5.8.0 already, and the wait, the log line and the deferral are the project's own `RequestWindows` and sweep code. The written cost to build, keep and fix the change and its tests is about 10k to 20k tokens and 2 to 4 hours.

No internal code is deleted. The `_remaining_ratio` closure at `src/devops_cli/commands/roadmap_jobs.py:1626` goes, replaced by `RequestWindows.remaining_ratio()`.
