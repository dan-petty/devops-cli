# Tasks

## 1. The poll loop logs its error and polls again

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`,
`tests/server/test_service_job_probe.py`. Changes: `tests/server/test_service_loops.py` (new),
`src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 1.1 Write the failing tests of the poll loop in the new `tests/server/test_service_loops.py`, in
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
- [ ] 1.2 Change `_tick_loop` of `src/devops_cli/server/service.py` as decision 2 of `design.md`
  gives it: read `self._stop_event` first, call a new helper `_poll_or_log`, and wait
  `self.poll_interval()` after each poll. `_poll_or_log` catches `Exception`, and logs
  `MESSAGES.serve.poll_failed` with `kind=type(error).__name__`, `error=error` and
  `seconds=f"{self.poll_interval():g}"`, with `exc_info=True`. Add `poll_failed` to `ServeMessages`
  of `src/devops_cli/lang/en/messages.py` with the text and the comment of decision 4 of
  `design.md`, beside `rows_start_failed`. Extend the docstring of `_tick_loop` with the guard.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py -k poll`
- [ ] 1.3 Regenerate the command pages, which a message of `src/devops_cli/lang/` requires. The
  messages of `MESSAGES.serve` appear in no page, so the run leaves no change; a diff means a page
  names one, and it is committed with the change.
  - Verification: `$ uv run devops docs generate`

## 2. The Lease task logs an error of the read and reads again

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/k8s/lease.py`,
`tests/server/test_service_rows_lease.py`. Changes: `tests/server/test_service_loops.py`,
`src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`.

- [ ] 2.1 Add the failing tests of the read of the rows state to `tests/server/test_service_loops.py`,
  with a fake lease of `name = CONST_SERVICE_ROWS_LEASE_NAME` and a `timing` that the test picks, an
  `acquire` that returns at once, a `keep` that waits on an `asyncio.Event` that nothing sets, and a
  `held` of True; a `_FakeClock` whose `__call__` returns its `datetime` and whose `sleep(seconds)`
  moves it by the seconds of the wait, passed as `clock=_clock` and `sleep_func=_clock.sleep`; and a
  `read_row_state` fake that counts its calls. The cases are:
  - `test_a_read_of_the_rows_state_that_raises_is_logged_and_read_again`: the fake read raises
    `RuntimeError("the volume answered with no file")` on its first call, and sets
    `manager._stop_event` and returns on its second; the test runs
    `asyncio.run(asyncio.wait_for(manager._hold_rows(lease), timeout=5))`; assert that the fake read
    was called twice, that the log of `devops_cli.server.service` holds one record of `levelno >=
    logging.ERROR` with `exc_info` set and `RuntimeError` in its message, that the waits are
    `[lease.timing.retry]`, and that `manager._rows_started` is False.
  - `test_a_read_of_the_rows_state_that_keeps_failing_ends_the_rows_task`: the fake read raises on
    every call, the timing is `LeaseTiming(retry=0.05, renew_deadline=0.05)`, and the test runs an
    inner `async def run()` that awaits `manager.start()` and then
    `asyncio.wait_for(manager._rows_task, timeout=5)`; assert that the fake read was called twice,
    that the log holds two records of `levelno >= logging.ERROR` with `exc_info` set whose last
    message equals `MESSAGES.serve.rows_read_stopped.format(lease=lease.name, seconds="0.05",
    kind="RuntimeError", error="the volume answered with no file")`, that `manager._rows_started` is
    False, and that `manager.is_healthy()` is False.
  - `test_a_devops_cli_error_of_the_read_is_logged_once_and_starts_no_row`: the fake read raises
    `DevOpsCLIError("the ledger could not be read")`; assert that it was called once, that the log
    holds one record with `exc_info` set whose message equals
    `MESSAGES.serve.rows_start_failed.format(lease=lease.name, kind="DevOpsCLIError", error="the
    ledger could not be read")`, and that `manager._rows_started` is False.
  Run the file and see the first two fail on the missing records and on one read.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py -k read`
- [ ] 2.2 Change `_hold_rows` of `src/devops_cli/server/service.py` as decision 3 of `design.md`
  gives it: add `_read_state_for_rows(lease) -> bool` with the window of `lease.timing.renew_deadline`
  and the wait of `lease.timing.retry`, return before `_start_rows` when it returns False, and keep
  the `DevOpsCLIError` path with `rows_start_failed`. Add `timedelta` to the `datetime` import, add
  `rows_read_failed` and `rows_read_stopped` to `ServeMessages` with the texts and comments of
  decision 4 of `design.md`, and extend the docstring of `_hold_rows` with the retry and the window.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_loops.py`
- [ ] 2.3 Run the suites of the Service that hold the Lease, the probe and the stop, so the guard
  breaks neither path.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_rows_lease.py tests/server/test_service_job_probe.py tests/server/test_server_service.py tests/server/test_service_manager.py`

## 3. The document of the Lease names the read window

Kind: documents. Reads: `docs/CLUSTER.md`. Changes: `docs/CLUSTER.md`.

- [ ] 3.1 In the paragraph of the Lease at `docs/CLUSTER.md:38`, after `A holder that cannot renew
  the Lease for 10 s stops its rows, and /healthz fails until the container starts again.`, add: `A
  read of the state that fails for an error that is no DevOpsCLIError is logged at ERROR with its
  trace and tried again each 2 s for the 10 s of the renew deadline; a read that still fails starts
  no row, so /healthz fails until the container starts again.` Keep the rest of the paragraph and
  its links unchanged.
  - Verification: `$ uv run devops docs check`
- [ ] 3.2 Check the paragraph with the Markdown and the prose checks of the repository.
  - Verification: `$ uv run pre-commit run rumdl-check --hook-stage manual --files docs/CLUSTER.md`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9602-log-an-error-that-ends-the`.
- Pending an agent: run `uv run pytest -n 4 tests/server/test_service_loops.py` on the merged default
  branch and post the pass count, or the failing test id and its assertion, in one comment on #9602.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
