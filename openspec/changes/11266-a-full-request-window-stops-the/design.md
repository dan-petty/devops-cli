# Design: #11266

## Context
See `proposal.md` - Why. The pieces that the change joins:

- `RequestWindows.admit` is the process-wide GitHub request gate that `install_shared_windows` sets with `set_request_gate(windows.admit)` (`src/devops_cli/roadmap/shared_state.py:449`). It takes no arguments that name the caller, so the caller's row and its wait limit must reach it through the request scope that `admit` already reads at `src/devops_cli/roadmap/shared_state.py:322`.
- `_take` reads the window statistics once per pass and gives the seconds until each full window has room (`src/devops_cli/roadmap/shared_state.py:264`). The full window and its reset time are therefore known at the moment that `admit` starts to wait.
- `run_due_jobs` catches the error of each row and raises a `RoadmapRunError` whose cause is an `ExceptionGroup` (`src/devops_cli/roadmap/run.py:2173`). `run_sweep_for_repo` sees that wrapped error inside `keep_going` (`src/devops_cli/roadmap/sweep.py:335`).
- The near-cap skip of the sweep reads one number that the caller gives (`should_skip_near_cap`, `src/devops_cli/roadmap/sweep.py:223`). Today the caller reads the window of all requests only (`src/devops_cli/commands/roadmap_jobs.py:1629`).

## Goals / Non-Goals
- Goal: a full shared window names itself in the log, and a sweep row stops waiting after 60 seconds, becomes deferred, and lets the sweep go on.
- Goal: the near-cap skip sees a full write-request window.
- Non-goal: a change of a configured limit, or of the number of requests that `redeliver` sends (#11242).
- Non-goal: a wait limit outside a sweep row. A stage Job, a router round and a webhook delivery keep the wait with no limit.

## Decisions

### The wait limit travels in the request scope
Add `wait_limit_seconds: float | None = None` to `RequestScope` (`src/devops_cli/github/request_scope.py:29`) and a `wait_limit_seconds` keyword to `request_scope`. Add `request_wait_limit()` next to `request_labels()`. `request_labels()` keeps giving the two metric labels only, because the label sets of the metrics are bounded (`src/devops_cli/github/request_scope.py:60`).

`run_sweep_for_repo` opens `request_scope(row=name, wait_limit_seconds=CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS)` around the runner and the reread of each row. The inner `request_scope(row=row.name)` of `run_due_jobs` (`src/devops_cli/roadmap/run.py:2106`) keeps every field that it does not set, because `request_scope` uses `replace` (`src/devops_cli/github/request_scope.py:49`), so the limit stays for each request of the row.

The constant `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS` (60.0 s) goes in `src/devops_cli/config/constants.py` next to `CONST_ROADMAP_WINDOW_WAIT_SLICE_SECONDS`.

Rejected: add a wait-limit argument to each GitHub call. It changes each call site of the session and of `gh`, and a call that misses the argument would wait with no limit while it runs inside a sweep.

### `_take` names the full window and its wait
`_take` gives `tuple[str, float] | None`: the name of the full window that resets last (the one that decides the wait), and the seconds until it has room. The name is `<scope>/<granularity>`, which is `all/hour`, `content/hour` or `content/minute` from `item.GRANULARITY.name` (`hour` or `minute` for `limits` 5.8.0). The reset of another full window that resets earlier does not decide the wait, so the log names the window that the wait awaits.

When a window holds no room between the read and the take, `_take` gives the same name with `0.0` as before; the next pass reads the statistics again.

Rejected: read the window statistics again inside `admit` to name the window. It adds store commands for each wait and can name a window that another pod has filled after the take.

### One log line at the start of the wait
`admit` keeps a local flag. On the first pass that must wait, it logs `MESSAGES.serve.window_wait` at the info level once, with the window, the row from `request_labels()["row"]`, the installation and the expected seconds rounded to whole seconds. Each later pass of the same wait logs nothing. The wait ends when the windows have room, when a stop ends it, or when the limit of the scope ends it.

Rejected: log each sleep slice. A wait of 40 seconds writes 40 lines, and the reader cannot find the start of the wait.

### The limit counts the time that the request waited
`admit` adds the seconds of each wait slice to a local total. Before it sleeps a slice, it raises `RequestWindowWaitTimeout` when the slice would take the total past the limit of the scope, so a sweep row waits at most 60 seconds and not one slice more. Counting the slices that the request asked to wait for makes the limit the same under a faked clock (`tests/support/fakes/clock.py`, `ClockFake.sleep`) as under the real one.

`RequestWindowWaitTimeout` is a `RoadmapRunError` in `src/devops_cli/exceptions/roadmap.py` with `error_code = "REQUEST_WINDOW_WAIT_TIMEOUT"`, exported from `src/devops_cli/exceptions/__init__.py`. It is not a `ServiceStoppingError`: a stop ends a run, and a deferral only ends a row.

A deferred row is not at fault, so it is no failed round of its job: `_count_failure` (`src/devops_cli/roadmap/run.py:1903`) returns before it counts the round, as it does for a stop, and `failed_result` (`src/devops_cli/roadmap/work_span.py:30`) gives `CONST_SERVICE_JOB_RESULT_HELD`, so `failed_class` gives `none` (`src/devops_cli/roadmap/work_span.py:54`). A helper `deferred_by_window(exc)` in `src/devops_cli/exceptions/roadmap.py` holds that test, and the sweep uses the same helper.

Rejected: return `False` from `admit`. The gate callback `set_request_gate(windows.admit)` and each call site expect no return value, so a request could not tell a refused admit from a granted one.

### `keep_going` hands the deferral to the sweep
`keep_going` in `src/devops_cli/roadmap/sweep.py:172` gains the keyword `deferred: list[str] | None = None`. When the caught error holds a `RequestWindowWaitTimeout` through its cause or its group and `deferred` is given, `keep_going` appends the row name to `deferred` and logs one warning line from the new `MESSAGES.roadmap.sweep_row_deferred`, and does not add the part to `failed`. Without `deferred` the error is a failed part as any other, because no caller outside the sweep row loop can get it: only a sweep row sets a wait limit.

`run_sweep_for_repo` passes `deferred` for each row, so a deferred row leaves `ran`, skips the line that the tick adds to `failed`, and the loop goes on with the next row. The success time of `ROADMAP_SWEEP_LAST_SUCCESS_TIMESTAMP` is sent when `failed` is empty (`src/devops_cli/roadmap/sweep.py:341`), so a sweep with a deferred row and no failed part still sends it: a deferred row did its part, and the next sweep runs it again when it is due.

Rejected: catch the raw `RequestWindowWaitTimeout` in `run_sweep_for_repo`. `run_due_jobs` raises the `RoadmapRunError` before the sweep sees the row, so the sweep gets the wrapped error and not the timeout.

### `SweepResult.deferred` and the result line
`SweepResult` gains `deferred: tuple[str, ...] = ()`. `devops roadmap sweep` prints `Swept <repo>: ran=<n> skipped_budget=<n> deferred=<names> failed=<n>`, with the names joined by `,` and `-` when no row was deferred. The existing assertions of the line at `tests/roadmap/test_roadmap_sweep.py:346` change with it.

Rejected: reuse `skipped_budget`. It hides whether the row never started or started and waited, and an operator reads the two differently.

### The smaller free part of the two hourly windows
`RequestWindows.remaining_ratio()` in `src/devops_cli/roadmap/shared_state.py` reads the hourly window of all requests and the hourly window of the content requests with `spent()` and `spent(content=True)` and gives the smaller of `(limit - spent) / limit`. `_remaining_ratio` in `src/devops_cli/commands/roadmap_jobs.py:1626` becomes `windows.remaining_ratio()`. `should_skip_near_cap` keeps its signature and its threshold of `SWEEP_NEAR_CAP_RATIO`.

Rejected: change `should_skip_near_cap` to take two ratios. It puts the knowledge of the window names and the limits of `limits` into the sweep, and each caller would still have to give both numbers.

## Risks / Trade-offs
- [A row deferred when the window is full sends its requests again at its next interval, so the sweep of a full write window can repeat the same work] → The deferral is a bounded loss, which is better than a stopped sweep that holds the lock and runs no later row. The volume of `redeliver` stays the open issue #11242.
- [A deferred row's row runner may have written a partial result before it waited] → The request that times out raises inside the row, and the row records no success: `run_due_jobs` keeps the row out of `succeeded_jobs` (`src/devops_cli/roadmap/run.py:2120`), so the next round runs the row again on its due schedule.
- [The 60-second limit is a constant and not a setting] → The issue puts the limits in the config out of scope; the constant sits beside the other wait constants of the window.

## Open Questions
- Should a deferred row of a sweep with an event run before the other rows of the next sweep? The sweep of an event already puts the rows of its event first (`rows_of_event_first`, `src/devops_cli/roadmap/sweep.py:378`), and the issue asks for no further order. A later item can add a due mark for a deferred row if the logs show that a row is deferred often.
