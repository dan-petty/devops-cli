# Tasks

## 1. Behavior: the wait line and the wait limit of a request scope

- [ ] 1.1 Write the tests of the wait log line, the wait limit of a request scope, the shared limit of two requests in one scope and the wait with no limit, and the test that `deferred_by_window` is false for a group with a real failure, in `tests/roadmap/test_shared_state.py`, and the test that a deferred round counts in no failure ledger in `tests/roadmap/test_due_jobs.py`, and see them fail. The test of the wait line reads the records of the level WARNING and does not lower the level of the logger
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py tests/roadmap/test_due_jobs.py -q`
- [ ] 1.2 Add `RequestWaitBudget`, the `wait_budget` field, the `wait_limit_seconds` keyword and `request_wait_budget()` to `src/devops_cli/github/request_scope.py`, and `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS` (60.0) to `src/devops_cli/config/constants.py`
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py -q`
- [ ] 1.3 Add `RequestWindowWaitTimeout` and `deferred_by_window` to `src/devops_cli/exceptions/roadmap.py`, export them from `src/devops_cli/exceptions/__init__.py`, and add the messages `serve.window_wait`, `serve.window_wait_timeout` to `src/devops_cli/lang/en/messages.py`
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py -q`
- [ ] 1.4 Make `_take` in `src/devops_cli/roadmap/shared_state.py` give the full window name with the wait, add `RequestWindows.remaining_ratio()`, write the one wait line at the warning level at the start of a wait, reserve each wait slice in the shared budget of the request scope, and raise `RequestWindowWaitTimeout` when the reserve would pass the limit of the budget
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py -q`
- [ ] 1.5 Let a deferred row be no failed round of its job: `_count_failure` in `src/devops_cli/roadmap/run.py` returns before it counts the round, and `failed_result` in `src/devops_cli/roadmap/work_span.py` gives `held`
  - Verification: `$ uv run pytest tests/roadmap/test_shared_state.py tests/roadmap/test_due_jobs.py tests/roadmap/stage/test_roadmap_stage_failure_class.py -q`

## 2. Behavior: the smaller window and the deferred row of the sweep

- [ ] 2.1 Write the tests of the near-cap skip with a full write window, of the deferred row whose two waiting requests pass 60 seconds in total, of the read-only row that still runs, and of the deferred orphan check, in `tests/roadmap/test_roadmap_sweep.py`, and see them fail
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py -q`
- [ ] 2.2 Write the test of an item write that passes the limit in `tests/commands/test_roadmap_sweep_failures.py`, in the form of `test_an_item_write_that_gets_no_answer_from_valkey_ends_the_run_with_status_75`, and see it fail: the row `implement` syncs the Status of two items through `sync_statuses`, the first write raises `RequestWindowWaitTimeout`, and the test expects 1 write, a deferred row, no failed row, the row `stage` after it, and status 0
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_failures.py -q`
- [ ] 2.3 Add `RequestWindowWaitTimeout` to `STOP_THE_RUN` in `src/devops_cli/roadmap/stage/stage.py`, and name it in the docstring of `write_each`
  - Verification: `$ uv run pytest tests/roadmap/stage -q`
- [ ] 2.4 Add the message `roadmap.sweep_row_deferred` to `src/devops_cli/lang/en/messages.py`, add `deferred_on_wait` with that message as its log line and `SweepResult.deferred`, and run the orphan check and each row of `run_sweep_for_repo` inside `deferred_on_wait` and a `request_scope` of its name and `CONST_ROADMAP_SWEEP_ROW_WAIT_SECONDS`, in `src/devops_cli/roadmap/sweep.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py tests/commands/test_roadmap_sweep_failures.py -q`
- [ ] 2.5 Give `windows.remaining_ratio` to the sweep, or `None` with no windows, in `src/devops_cli/commands/roadmap_jobs.py`, and name each deferred row in the result line of `devops roadmap sweep`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py tests/commands/test_roadmap_sweep_failures.py -q`
- [ ] 2.6 Generate the command documentation again for the new messages and the new result line
  - Verification: `$ uv run devops docs generate`

## 3. Documents

- [ ] 3.1 Correct the row BG1 of `docs/SERVICE_PATTERNS.md`: the sweep skips the low-priority rows near the cap of the smaller of the two hourly windows, and a row of a sweep waits at most 60 seconds for a window
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The number of requests that `redeliver` sends stays as it is; #11242 covers it.
- Pending an agent: 7 days after the release, count the wait lines and the lines of a deferred row in Loki, with a query on `{service_name="roadmap-sweep"}` and the text of each message. Count the pods that ended at the deadline with `kubectl -n devops get pods -l app.kubernetes.io/component=roadmap-sweep` and exit code 143; a failed Workflow and its pods stay for 8 days, so one read shows the 7 days. Post the three counts in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
