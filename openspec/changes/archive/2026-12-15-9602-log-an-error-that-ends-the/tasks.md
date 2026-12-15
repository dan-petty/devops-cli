# Tasks

## 1. The poll loop logs its error and polls again

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`,
`tests/server/test_service_job_probe.py`. Changes: `tests/server/test_service_loops.py` (new),
`src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 1.1 Write the failing tests of the poll loop in the new `tests/server/test_service_loops.py`, in
  the style of `tests/server/test_service_job_probe.py`: a `_config()` that returns
  `ServiceConfig(repos=["example-org/repo1"], github_app=GitHubAppConfig(app_id=1001,
  installation_ids={"example-org": 42}, slug="bot"))`, a `_sleep` that records its seconds in a list
  and returns at once, and a subclass `_ServiceWithFakePoll` of `ServiceManager` that appends to a
  `calls` list and calls the fake in place of `_poll`. The cases are:
  - `test_a_poll_that_raises_is_logged_at_error_and_the_next_poll_runs`: the fake raises
    `KeyError("pause")` on its first call and sets `manager._stop_event` on its second; the test runs
    `asyncio.run(asyncio.wait_for(manager._tick_loop(), timeout=5))` under `caplog.at_level(
    logging.ERROR, logger="devops_cli.server.service")` and asserts that `calls` is `[1, 2]`, that the
    log holds one record of `levelno >= logging.ERROR` whose `exc_info is not None` and whose message
    holds `KeyError`, and that the task is done.
  - `test_a_stop_that_is_set_before_the_start_polls_nothing`: set `manager._stop_event` before the
    task starts, run the loop under the same `caplog`, and assert that `calls` is `[]`, that the loop
    ended, and that the log holds no record of `levelno >= logging.ERROR`.
  Run the file and see the second test fail on `calls == [1]`, which the probe of `proposal.md`
  showed, and the first fail on the missing record.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py -k poll`
- [x] 1.2 Change `_tick_loop` of `src/devops_cli/server/service.py` as decision 2 of `design.md`
  gives it: read `self._stop_event` first, call a new helper `_poll_or_log`, and wait
  `self.poll_interval()` after each poll. `_poll_or_log` catches `Exception`, and logs
  `MESSAGES.serve.poll_failed` with `kind=type(error).__name__`, `error=error` and
  `seconds=f"{self.poll_interval():g}"`, with `exc_info=True`. Add `poll_failed` to `ServeMessages`
  of `src/devops_cli/lang/en/messages.py` with the text and the comment of decision 4 of
  `design.md`, beside `rows_start_failed`. Extend the docstring of `_tick_loop` with the guard.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py -k poll`
- [x] 1.3 Regenerate the command pages, which a message of `src/devops_cli/lang/` requires. The
  messages of `MESSAGES.serve` appear in no page, so the run leaves no change; a diff means a page
  names one, and it is committed with the change.
  - Verification: `$ uv run devops docs generate`

## 2. The Lease task logs an error of the read, renews the Lease and reads again

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/k8s/lease.py`,
`tests/server/test_service_rows_lease.py`. Changes: `tests/server/test_service_loops.py`,
`src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 2.1 Add the failing tests of the read of the rows state to `tests/server/test_service_loops.py`,
  with a fake lease of `name = CONST_SERVICE_ROWS_LEASE_NAME` and a `timing` of `LeaseTiming()`, an
  `acquire` that returns at once, a `keep` that records that it started and then waits on an
  `asyncio.Event` that the test sets when it ends, a `sleep_func` that records its seconds and
  returns at once, and a `read_row_state` fake that counts its calls. The cases are:
  - `test_a_read_of_the_rows_state_that_raises_is_logged_and_read_again`: the fake read raises
    `RuntimeError("the volume answered with no file")` on its first call, and sets
    `manager._stop_event` and returns on its second; the test runs
    `asyncio.run(asyncio.wait_for(manager._hold_rows(lease), timeout=5))`; assert that the fake read
    was called twice, that the log of `devops_cli.server.service` holds one record of `levelno >=
    logging.ERROR` with `exc_info` set and `RuntimeError` in its message, that the waits are
    `[lease.timing.retry]`, and that `manager._rows_started` is False.
  - `test_the_lease_is_kept_while_the_read_is_tried_again`: the fake read raises on its first call
    and, on its second, records whether the fake `keep` started and is not done, and sets
    `manager._stop_event`; assert that both are true.
  - `test_a_loss_of_the_lease_during_the_read_starts_no_row`: the fake `keep` returns at once and
    the fake read raises on every call; the test runs an inner `async def run()` that awaits
    `manager.start()` and then `asyncio.wait_for(manager._rows_task, timeout=5)`; assert that
    `manager._rows_started` is False, that the log holds a record equal to
    `MESSAGES.serve.rows_lease_lost.format(lease=lease.name, seconds="10")`, and that
    `manager.is_healthy()` is False.
  - `test_a_devops_cli_error_of_the_read_is_logged_once_and_starts_no_row`: the fake read raises
    `DevOpsCLIError("the ledger could not be read")`; assert that it was called once, that the log
    holds one record with `exc_info` set whose message equals
    `MESSAGES.serve.rows_start_failed.format(lease=lease.name, kind="DevOpsCLIError", error="the
    ledger could not be read")`, and that `manager._rows_started` is False.
  Run the file and see the first three fail: the first on the missing record, the second on the
  `keep` that starts after the read, and the third on the rows that start after the read.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py -k read`
- [x] 2.2 Change `_hold_rows` of `src/devops_cli/server/service.py` as decision 3 of `design.md`
  gives it: start `lease.keep()` as a child task after `acquire`, add
  `_read_state_for_rows(lease, keeper) -> bool` with the wait of `lease.timing.retry`, cancel the
  child task in a `finally`, and log the loss of the Lease and stop the rows when the child task
  ended before the cancel. Keep the `DevOpsCLIError` path with `rows_start_failed`. Add
  `rows_read_failed` to `ServeMessages` with the text and the comment of decision 4 of `design.md`,
  and extend the docstring of `_hold_rows` with the retry and the renewal. Read the type of the
  task, `asyncio.Task[None]`, so that `uv run mypy src/devops_cli/server/service.py` passes.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py`
- [x] 2.3 Run the suites of the Service that hold the Lease, the probe and the stop, so the guard
  breaks neither path. A test that counts the calls of `keep` or reads its order against the read
  needs the new order: `keep` starts before the read.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_rows_lease.py tests/server/test_service_job_probe.py tests/server/test_server_service.py tests/server/test_service_manager.py`

## 3. The document of the Lease names the retry of the read

Kind: documents. Reads: `docs/CLUSTER.md`. Changes: `docs/CLUSTER.md`.

- [x] 3.1 In the paragraph of the Lease in the section of the rollout of `roadmap-service`
  (`grep -n "A holder that cannot renew" docs/CLUSTER.md`), after `A holder that cannot renew the
  Lease for 10 s stops its rows, and /healthz fails until the container starts again.`, add: `A
  read of the state that fails for an error that is no DevOpsCLIError is logged at ERROR with its
  trace and tried again each 2 s, and the pod renews the Lease while it reads, so the pod starts its
  rows when a read returns.` Keep the rest of the paragraph and its links unchanged.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Check the paragraph with the Markdown and the prose checks of the repository.
  - Verification: `$ uv run pre-commit run rumdl-check --hook-stage manual --files docs/CLUSTER.md`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9602-log-an-error-that-ends-the`.
- Pending an agent: run `uv run pytest -n 4 tests/server/test_service_loops.py` on the merged default
  branch and post the pass count, or the failing test id and its assertion, in one comment on #9602.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
