# Tasks

## 1. Charge each sleep to the test that started the thread

Kind: behavior.

- [x] 1.1 Add the failing test `test_a_thread_of_an_earlier_test_charges_no_later_test` to
  `tests/invariants/test_hermetic_floor.py`. It runs a `pytester` session through `_run_with_floor`
  in which `test_a_starts_a_thread_that_outlives_it` starts a daemon thread named `leaky-sleeper`
  that waits on a `threading.Event` and then calls `time.sleep(0.3)`, and
  `test_b_sleeps_nothing` sets the event, waits `THREAD_HANDOFF_BOUND_SECONDS` of
  `tests/support/waits.py` for the sleep to end and asserts `charged_seconds() == 0.0`. The test
  asserts `result.assert_outcomes(passed=2)` and carries `@pytest.mark.real_sleep`, as the other
  floor cases of the file do. It fails on the base, where `test_b_sleeps_nothing` errors with
  `real sleep of 0.30 s exceeded 0.25 s budget`.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k thread_of_an_earlier_test`
- [x] 1.2 Replace the process-wide total of `tests/support/sleep_budget.py` with the owner ledger:
  `begin_test(nodeid)` pushes a window, records the calling thread as owned by the test, keeps
  the owner it replaced and drops an earlier late charge of the nodeid, `end_test(active)` pops the
  window and restores that owner, `own_thread` and `disown_thread` record and remove the owner of a
  thread in a `weakref.WeakKeyDictionary[threading.Thread, str]`, `charged_seconds()` returns the
  total of the window on top of the stack, `take_late_charges(nodeids)` removes and returns
  `{nodeid: (seconds, thread name)}` for those nodeids, and `charge` adds to the open window of the
  owner at any level of the stack, adds to the late ledger when the owner has no open window, and
  returns for a thread with no owner and inside a poll. Delete `_CHARGED_SECONDS`. In `tests/conftest.py`, add
  `_install_thread_owner_hook` that replaces `threading.Thread.start` once per process with a
  function that records the owner before the original start and disowns the thread when it raises,
  call it from both sleep fixtures, and replace the `before` and `slept` arithmetic of
  `refuse_real_sleeps` with `begin_test` and `end_test` around the `yield`. State the rule in the
  docstring of the module.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k thread_of_an_earlier_test`

## 2. Report a charge that arrives after its owner test ended

Kind: behavior.

- [x] 2.1 Extend `test_a_thread_of_an_earlier_test_charges_no_later_test` to assert the report of
  the late charge: `result.assert_outcomes(passed=2, errors=1)`, and one line of the run holds the
  nodeid `test_inner.py::test_a_starts_a_thread_that_outlives_it` and the name `leaky-sleeper`. It
  fails on the state of group 1, where the session reports no error.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k thread_of_an_earlier_test`
- [x] 2.2 Make `refuse_real_sleeps_session` in `tests/conftest.py` take `request`, call
  `take_late_charges({item.nodeid for item in request.session.items})` after its `yield`, and call
  `pytest.fail` with `pytrace=False` for each owner nodeid whose charge passes
  `REAL_SLEEP_BUDGET_SECONDS`. The message holds the seconds, the name of the thread, the nodeid of
  the owner test and the advice to fake the clock or to stop the thread at its source.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k thread_of_an_earlier_test`

## 3. Pin the budget of the test's own thread and the un-owned thread

Kind: other.

- [x] 3.1 Add three cases to `tests/invariants/test_hermetic_floor.py`.
  `test_a_thread_of_the_test_that_sleeps_past_the_budget_fails_that_test` runs a `pytester` session
  whose single test starts a thread named `own-sleeper` that sleeps 0.3 s and joins it with
  `THREAD_HANDOFF_BOUND_SECONDS`, and asserts `result.assert_outcomes(passed=1, errors=1)` with
  `real sleep of 0.30 s exceeded 0.25 s budget` in a line of the run.
  `test_a_sleep_of_a_thread_with_no_owner_charges_no_test` runs a `pytester` session whose single
  test starts a thread with `_thread.start_new_thread`, which does not go through
  `threading.Thread.start`, so no test owns it (in the in-process `pytester` session a thread that
  the module starts at collection is owned by the outer test). The thread sleeps 0.3 s and sets a
  `threading.Event`; the test waits for the event with `wait_until` and asserts
  `charged_seconds() == 0.0`, and the run asserts `result.assert_outcomes(passed=1)`.
  `test_a_late_charge_within_the_budget_fails_nothing` runs the two tests of task 1.1 through
  `_run_with_floor` two times in the same `pytester` directory: first with a sleep of 0.3 s, which
  gives `passed=2, errors=1`, then with a sleep of 0.01 s, which must give `passed=2`. The two runs
  have the same nodeids, so the second run proves that a late charge of an earlier session in the
  process adds nothing to a later one.
  Each case carries `@pytest.mark.real_sleep`. The current floor cases
  `test_the_floor_refuses_real_sleeps_exceeding_budget`,
  `test_the_floor_refuses_real_sleep_async_exceeding_budget` and
  `test_a_wait_until_poll_past_the_budget_is_charged_nothing` pin the sleep of the test's main
  thread and the poll exemption, and pass with no change.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k "sleep or thread"`

## 3b. Give a new thread the owner of the thread that starts it

Kind: behavior.

- [x] 3b.1 Add the failing test `test_a_thread_started_by_a_leaked_thread_charges_its_owner_test` to
  `tests/invariants/test_hermetic_floor.py`. In a `pytester` session through `_run_with_floor`,
  `test_a_starts_a_thread_that_starts_a_thread` starts a daemon thread named `leaky-parent` that
  waits on an Event and then starts a daemon thread named `grandchild` that sleeps 0.3 s, and
  `test_b_sleeps_nothing` sets the Event, waits with `wait_until` and asserts
  `charged_seconds() == 0.0`. The run gives `passed=2, errors=1`, and one line names the first test
  and `grandchild`. It fails on the base, where the child belongs to the test that runs at start
  time.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k leaked_thread`
- [x] 3b.2 Add `owner_of_current_thread()` to `tests/support/sleep_budget.py` in place of
  `running_test()`, and make the `threading.Thread.start` wrapper of `tests/conftest.py` record the
  owner of the thread that calls `start`. The main thread of a test is owned through `begin_test`,
  and a thread with no owner starts threads that own nothing.
  Verification: `$ uv run pytest -n 4 tests/invariants/test_hermetic_floor.py tests/support`

## 4. Run the full suite

Kind: other.

- [x] 4.1 Run `make test` on the branch. When the session end reports a late charge, stop that
  thread at its source in the same pull request and give its behaviour a case in the test file that
  owns it; the message names the owner test and the thread. When a test that runs an inner
  `pytester` session needs another outcome, correct its assertion. Keep the
  `@pytest.mark.real_sleep` markers of the tests that sleep for real.
  Verification: the CI shards 1 to 6 of `Tests & Coverage` on head 4736cdb41 run the full suite and
  passed (run 48173051282, workflow `CI Quality Gate`). No local `make test` ran; only scoped
  tests ran locally.

## 5. State the rule of the floor in the document

Kind: other.

- [x] 5.1 Rewrite the real-sleep paragraph of `docs/TESTING.md` (the bullet of "Waiting for another
  thread"): the floor charges a sleep to the test that started the thread that made it, records the
  owner at `threading.Thread.start`, charges no test for a thread that no test started, fails a test
  at its teardown past `REAL_SLEEP_BUDGET_SECONDS`, and fails the session at its end for a charge
  that arrives after its owner test ended, naming the owner and the thread (#9079). Keep the poll
  exemption of `wait_until` and the rule of `wait_while_running`.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/invariants/test_hermetic_floor.py -k "sleep or thread"` on `main` after the merge and post one comment on #9079 with the summary line of the run, which must show every selected test passed and no `real sleep` failure.
- A later item stops the leaked thread of the shard 2 run at its source. No issue is open for it yet: the first session-end message of this floor names the owner test and the thread, and that item takes the name.
