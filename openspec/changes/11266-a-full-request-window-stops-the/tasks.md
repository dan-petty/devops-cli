# Tasks

## 1. Behavior: the wait line and the wait limit of a request scope

- [ ] 1.1 Write the tests of the wait log line, the wait limit of a request scope, the shared limit of two requests in one scope, the wait with no limit in `tests/roadmap/test_shared_state.py`, and the test that a deferred round counts in no failure ledger in `tests/roadmap/test_due_jobs.py`, and see them fail
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py tests/roadmap/test_due_jobs.py -q`
- [ ] 1.2 Add `RequestWaitBudget`, the `wait_budget` field, the `wait_limit_seconds` keyword and `request_wait_budget()` to `src/devops_cli/github/request_scope.py`, and `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS` (60.0) to `src/devops_cli/config/constants.py`
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py -q`
- [ ] 1.3 Add `RequestWindowWaitTimeout` and `deferred_by_window` to `src/devops_cli/exceptions/roadmap.py`, export them from `src/devops_cli/exceptions/__init__.py`, and add the messages `serve.window_wait`, `serve.window_wait_timeout` to `src/devops_cli/lang/en/messages.py`
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py -q`
- [ ] 1.4 Make `_take` in `src/devops_cli/roadmap/shared_state.py` give the full window name with the wait, add `RequestWindows.remaining_ratio()`, write the one wait line at the start of a wait, reserve each wait slice in the shared budget of the request scope, and raise `RequestWindowWaitTimeout` when the reserve would pass the limit of the budget
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py -q`
- [ ] 1.5 Let a deferred row be no failed round of its job: `_count_failure` in `src/devops_cli/roadmap/run.py` returns before it counts the round, and `failed_result` in `src/devops_cli/roadmap/work_span.py` gives `held`
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py tests/roadmap/test_due_jobs.py tests/roadmap/stage/test_roadmap_stage_failure_class.py -q`

## 2. Behavior: the smaller window and the deferred row of the sweep

- [ ] 2.1 Write the tests of the near-cap skip with a full write window, of the deferred row whose two waiting requests pass 60 seconds in total, and of the read-only row that still runs, in `tests/roadmap/test_roadmap_sweep.py`, and see them fail
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py -q`
- [ ] 2.2 Add the message `roadmap.sweep_row_deferred` to `src/devops_cli/lang/en/messages.py`, give `keep_going` the keyword `deferred` and that message as its log line, add `SweepResult.deferred`, and run each row of `run_sweep_for_repo` inside a `request_scope` of its name and `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS`, in `src/devops_cli/roadmap/sweep.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py -q`
- [ ] 2.3 Read `windows.remaining_ratio()` as the remaining ratio of the sweep in `src/devops_cli/commands/roadmap_jobs.py`, and name each deferred row in the result line of `devops roadmap sweep`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py tests/commands/test_roadmap_sweep_failures.py -q`
- [ ] 2.4 Generate the command documentation again for the new messages and the new result line
  - Verification: `$ uv run devops docs generate`

## 3. Documents

- [ ] 3.1 Correct the row BG1 of `docs/SERVICE_PATTERNS.md`: the sweep skips the low-priority rows near the cap of the smaller of the two hourly windows, and a row of a sweep waits at most 60 seconds for a window
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The number of requests that `redeliver` sends stays as it is; #11242 covers it.
- Pending an agent: for 7 days after the release, read the log of each `roadmap-sweep` pod with `kubectl -n devops logs -l app.kubernetes.io/name=roadmap-sweep --since=7d` and post in one comment on the item the count of wait lines, the count of deferred rows, and the count of sweeps that ended at the 600-second deadline with exit code 143.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
