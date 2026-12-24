# Design: #11266

## Context
See `proposal.md` - Why. The pieces that the change joins:

- `RequestWindows.admit` is the process-wide GitHub request gate that `install_shared_windows` sets with `set_request_gate(windows.admit)` (`src/devops_cli/roadmap/shared_state.py:449`). It takes no arguments that name the caller, so the caller's row and its wait limit must reach it through the request scope that `admit` already reads at `src/devops_cli/roadmap/shared_state.py:322`.
- `_take` reads the window statistics once per pass and gives the seconds until each full window has room (`src/devops_cli/roadmap/shared_state.py:264`). The full window and its reset time are therefore known at the moment that `admit` starts to wait.
- `run_due_jobs` catches the error of each row and raises a `RoadmapRunError` whose cause is an `ExceptionGroup` (`src/devops_cli/roadmap/run.py:2173`). `run_sweep_for_repo` sees that wrapped error inside `keep_going` (`src/devops_cli/roadmap/sweep.py:335`).
- The rows that write items (`implement`, `stage`, `cleanup`) do it through `write_each` (`src/devops_cli/roadmap/stage/stage.py:1764`), and the row `open` has a loop of its own (`src/devops_cli/roadmap/open_row.py:262`). Each of them records a `DevOpsCLIError` as the failure of one item and goes on, but raises an error of `STOP_THE_RUN` (`src/devops_cli/roadmap/stage/stage.py:1757`).
- The near-cap skip of the sweep reads one number that the caller gives (`should_skip_near_cap`, `src/devops_cli/roadmap/sweep.py:223`). Today the caller reads the window of all requests only (`src/devops_cli/commands/roadmap_jobs.py:1629`).

## Goals / Non-Goals
- Goal: a full shared window names itself in the log, and a sweep row stops waiting after 60 seconds in total, becomes deferred, and lets the sweep go on.
- Goal: the near-cap skip sees a full write-request window.
- Non-goal: a change of a configured limit, or of the number of requests that `redeliver` sends (#11242).
- Non-goal: a wait limit outside a sweep row. A stage Job, a router round and a webhook delivery keep the wait with no limit.

## Decisions

### The wait limit travels in the request scope as one shared budget
Add `RequestWaitBudget` to `src/devops_cli/github/request_scope.py`. It is a small mutable object that holds `limit_seconds`, the total `waited_seconds` that its requests charged, and a lock. Its `reserve(seconds)` method adds the slice to `waited_seconds` and returns `True`, or returns `False` when the addition would pass `limit_seconds`. `RequestScope` (`src/devops_cli/github/request_scope.py:29`) gains `wait_budget: RequestWaitBudget | None = None`, with `compare=False`, because the budget is mutable state and not part of the scope's value.

`request_scope` gains the keyword `wait_limit_seconds: float | None = None`. When the caller gives it, the block gets a new `RequestWaitBudget` of that limit. When the caller does not give it, the block keeps the budget of the enclosing scope. Add `request_wait_budget()` next to `request_labels()`. `request_labels()` keeps giving the two metric labels only, because the label sets of the metrics are bounded (`src/devops_cli/github/request_scope.py:60`).

`run_sweep_for_repo` opens `request_scope(row=name, wait_limit_seconds=CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS)` around the runner and the reread of each row, so one budget serves the whole row. The inner `request_scope(row=row.name)` of `run_due_jobs` (`src/devops_cli/roadmap/run.py:2106`) keeps the budget object, because `request_scope` uses `replace` (`src/devops_cli/github/request_scope.py:49`) and its budget field is not set, so each request of the row charges the same total. The context copy of an anyio worker thread holds the same budget object, so requests that a row sends from several threads charge the same total.

The orphan check runs before the first row and does the first read of the open items (`_check_orphans`, `src/devops_cli/commands/roadmap_jobs.py:1631`). It gets a `request_scope` with the same limit and a budget of its own, so a full window of all requests cannot hold the sweep there until the deadline. The scope names the row `orphan_check`, so the wait line names it too. That is one new value of the `row` label, and the set of its values stays bounded.

The constant `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS` (60.0 s) goes in `src/devops_cli/config/constants.py` next to `CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS`.

Rejected: store only the float limit in the scope. A float gives each `admit` call no shared total, so the call keeps its own count, and a row with two waiting requests can wait 60 seconds for each request and pass the 60-second limit of the row (the case of the spec scenario with two 40-second waits). The shared budget counts the total of the row.

Rejected: add a wait-limit argument to each GitHub call. It changes each call site of the session and of `gh`, and a call that misses the argument would wait with no limit while it runs inside a sweep.

### `_take` names the full window and its wait
`_take` gives `tuple[str, float] | None`: the name of the full window that resets last (the one that decides the wait), and the seconds until it has room. The name is `<scope>/<granularity>`, which is `all/hour`, `content/hour` or `content/minute` from `item.GRANULARITY.name` (`hour` or `minute` for `limits` 5.8.0). The reset of another full window that resets earlier does not decide the wait, so the log names the window that the wait awaits.

When a window holds no room between the read and the take, `_take` gives the same name with `0.0` as before; the next pass reads the statistics again.

Rejected: read the window statistics again inside `admit` to name the window. It adds store commands for each wait and can name a window that another pod has filled after the take.

### One log line at the start of the wait
`admit` keeps a local flag. On the first pass that must wait, it logs `MESSAGES.serve.window_wait` at the warning level once, with the window, the row from `request_labels()["row"]`, the installation and the expected seconds rounded to whole seconds. Each later pass of the same wait logs nothing. The wait ends when the windows have room, when a stop ends it, or when the limit of the scope ends it.

Rejected: log at the info level. The root logger of a sweep pod has the level WARNING, and the OTLP handler sends an INFO record only for the loggers of `_INFO_EVENT_LOGGERS` (`src/devops_cli/telemetry/logging_bridge.py:207`). The line would reach neither the pod log nor Loki. A new entry in that set would also send each other INFO record of the module.

Rejected: log each sleep slice. A wait of 40 seconds writes 40 lines, and the reader cannot find the start of the wait.

### The limit counts the time that the row waited
`admit` reads `request_wait_budget()`. Before it sleeps each wait slice of `seconds`, it calls `budget.reserve(seconds)`. When the call returns `False`, the total waited seconds of the budget plus the slice would pass the limit, so `admit` raises `RequestWindowWaitTimeout` before it sleeps, and the row waited at most 60 seconds and not one slice more. When the call returns `True`, `admit` sleeps the slice. A later waiting request of the same row starts with the seconds that the earlier requests left in the budget, so the sum of the waits of each request of the row is at most 60 seconds. A scope with no budget keeps the wait with no limit. Counting the slices that the requests of the row asked to wait for makes the limit the same under a faked clock (`tests/support/fakes/clock.py`, `ClockFake.sleep`) as under the real one.

Rejected: keep the total in `admit`, one local total for each request. A row with two waiting requests can wait 60 seconds in the first request and again in the second request, so the row passes its limit and the sweep deadline still stops the sweep.

`RequestWindowWaitTimeout` is a `RoadmapRunError` in `src/devops_cli/exceptions/roadmap.py` with `error_code = "REQUEST_WINDOW_WAIT_TIMEOUT"`, exported from `src/devops_cli/exceptions/__init__.py`. It is not a `ServiceStoppingError`: a stop ends a run, and a deferral only ends a row.

A deferred row is not at fault, so it is no failed round of its job: `_count_failure` (`src/devops_cli/roadmap/run.py:1903`) returns before it counts the round, as it does for a stop, and `failed_result` (`src/devops_cli/roadmap/work_span.py:30`) gives `CONST_SERVICE_JOB_RESULT_HELD`, so `failed_class` gives `none` (`src/devops_cli/roadmap/work_span.py:54`). A helper `deferred_by_window(exc)` in `src/devops_cli/exceptions/roadmap.py` holds that test, and the sweep uses the same helper. It has the form of `ended_by_stop` (`src/devops_cli/exceptions/roadmap.py:87`): it follows the cause of an error, and a group is a deferral only when each member is one. A group that also holds a real failure is a failure.

Rejected: return `False` from `admit`. The gate callback `set_request_gate(windows.admit)` and each call site expect no return value, so a request could not tell a refused admit from a granted one.

### The timeout ends the row and not one item
Add `RequestWindowWaitTimeout` to `STOP_THE_RUN` in `src/devops_cli/roadmap/stage/stage.py:1757`. The budget of the row is spent, so each later item would get the same error. `write_each`, the row `open` and the other readers of the tuple then raise the timeout, `run_due_jobs` puts it in its group, and the sweep defers the row.

`StageWriter._recording` (`src/devops_cli/roadmap/stage/stage.py:2170`) stays as it is and records nothing at a timeout, as it does for an outage of `valkey-roadmap`. A record is a write of its own, and it would wait for the same full window.

Two more handlers record an error for one item: `RefineWriter._apply_or_record` (`src/devops_cli/roadmap/refine/refine.py:7844`) and `_record_failed_check_in` (`src/devops_cli/roadmap/intake/intake.py:1935`). They run in the Jobs of `refine` and `intake`, which have no wait limit. The two rows of the sweep only submit these Jobs, so the handlers do not change.

Rejected: give `write_each` the timeout through `also_stop` at each call. There are 12 calls, and a new call that misses the argument would make a deferred row a failed one again.

### `deferred_on_wait` hands the deferral to the sweep
Add the context manager `deferred_on_wait(deferred, name, repo)` to `src/devops_cli/roadmap/sweep.py`. When `deferred_by_window` is true for the error of its block, it appends `name` to `deferred`, logs one warning line from the new `MESSAGES.roadmap.sweep_row_deferred`, and ends the error. Each other error goes on. `run_sweep_for_repo` puts it inside `keep_going` for each row, with the name of the row, and for the orphan check, with the name `orphan_check`. `keep_going` does not change.

A deferred row leaves `ran`, adds nothing to `failed`, and the loop goes on with the next row. The success time of `ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP` is sent when `failed` is empty (`src/devops_cli/roadmap/sweep.py:341`), so a sweep with a deferred row and no failed part still sends it: a deferred row did its part, and the next sweep runs it again when it is due.

Rejected: a keyword `deferred` of `keep_going`. Its callers outside the sweep would get a second result that they never use, and its part name `row implement` is not the name that the result line needs.

Rejected: catch the raw `RequestWindowWaitTimeout` in `run_sweep_for_repo`. `run_due_jobs` raises the `RoadmapRunError` before the sweep sees the row, so the sweep gets the wrapped error and not the timeout.

### `SweepResult.deferred` and the result line
`SweepResult` gains `deferred: tuple[str, ...] = ()`. `devops roadmap sweep` prints `Swept <repo>: ran=<n> skipped_budget=<n> deferred=<names> failed=<n>`, with the names joined by `,` and `-` when no row was deferred. The existing assertions of the line at `tests/roadmap/test_roadmap_sweep.py:346` change with it.

Rejected: reuse `skipped_budget`. It hides whether the row never started or started and waited, and an operator reads the two differently.

### The smaller free part of the two hourly windows
`RequestWindows.remaining_ratio()` in `src/devops_cli/roadmap/shared_state.py` reads the hourly window of all requests and the hourly window of the content requests with `spent()` and `spent(content=True)` and gives the smaller of `(limit - spent) / limit`. The closure `_remaining_ratio` in `src/devops_cli/commands/roadmap_jobs.py:1626` goes: the command gives `windows.remaining_ratio`, and `None` when `install_shared_windows` gives no windows (a local run with no `roadmap.state.url`). `should_skip_near_cap` keeps its signature and its threshold of `SWEEP_NEAR_CAP_RATIO`.

Rejected: change `should_skip_near_cap` to take two ratios. It puts the knowledge of the window names and the limits of `limits` into the sweep, and each caller would still have to give both numbers.

## Risks / Trade-offs
- [A row deferred when the window is full sends its requests again at its next interval, so the sweep of a full write window can repeat the same work] → The deferral is a bounded loss, which is better than a stopped sweep that holds the lock and runs no later row. The volume of `redeliver` stays the open issue #11242.
- [A deferred row's row runner may have written a partial result before it waited] → The request that times out raises inside the row, and the row records no success: `run_due_jobs` keeps the row out of `succeeded_jobs` (`src/devops_cli/roadmap/run.py:2120`), so the next round runs the row again on its due schedule.
- [The limit is one budget for each row, so many rows that wait add up: the orphan check and the 12 rows that are not low priority could wait 780 seconds in total, which is more than the deadline of 600 seconds] → The window moves, so it gets room while the first rows wait. The longest wait of one request in a day of measurement was 197 seconds, which is 4 rows. The log now names each wait, so a sweep that still ends at the deadline shows the cause.
- [A full window writes one WARNING line for each request that waits, also in a stage Job or a router round] → The hourly windows cap the count of these lines at the count of requests, and each line is a real wait.
- [The 60-second limit is a constant and not a setting] → The issue puts the limits in the config out of scope; the constant sits beside the other wait constants of the window.

## Open Questions
- Should a deferred row of a sweep with an event run before the other rows of the next sweep? The sweep of an event already puts the rows of its event first (`rows_of_event_first`, `src/devops_cli/roadmap/sweep.py:378`), and the issue asks for no further order. A later item can add a due mark for a deferred row if the logs show that a row is deferred often.
