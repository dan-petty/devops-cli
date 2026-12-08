# Proposal: #9079

## Why

The real-sleep floor charges every `time.sleep` and `clock.sleep_async` of the worker process to
the test that runs, whatever thread made it (`tests/conftest.py:835-841`,
`tests/support/sleep_budget.py:28-35`). A thread that an earlier test started and did not stop
therefore fails a later test that sleeps nothing. On shard 2 of #8912 (run 47755425363, job
146418525374, 2026-12-07) the floor charged 0.27 s to
`tests/roadmap/test_roadmap_resolve_eval.py::test_scorer_writes_gold_score_and_enforces_bar`, a
test that makes no real sleep, and stopped roadmap item #3583 with the class `ci_infra`. The rerun
of the same job on the same commit passed, and #8912 changes only devcontainer and OpenSpec files,
so the charge came from the thread of another test (#9079).

## What Changes

- `tests/support/sleep_budget.py` keeps the charge of each test apart, and charges a sleep to the
  test that started the thread that made it. `begin_test` and `end_test` open and close the window
  of one test, `own_thread` records the owner of a new thread, and `owner_of_current_thread` names the owner of the thread that calls `start`, `charged_seconds`
  returns the charge of the running test alone, and `take_late_charges` removes and returns the
  charge that arrived after its owner test ended, by nodeid.
- `tests/conftest.py` wraps `threading.Thread.start` once per process to record the owner of each
  new thread, starts and closes the window of each test in `refuse_real_sleeps`, and makes
  `refuse_real_sleeps_session` fail at the end of the session for a late charge over the budget.
- `tests/invariants/test_hermetic_floor.py` runs six new `pytester` sessions in five cases: a thread of a
  first test that sleeps while a second test runs fails neither test and is reported at the session end, a
  thread of the test itself that sleeps over the budget fails that test at its teardown, a thread
  that a leaked thread starts is charged to the test that started the leaked thread, a thread
  that no test started charges no test and fails nothing, and a late charge within the budget fails
  nothing, also after an earlier session with the same nodeids had a late charge over the budget
  (this case runs two sessions).
- `docs/TESTING.md` states the rule of the charge, the late report and the un-owned thread.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `test-real-sleep-budget`: the rule of the real-sleep floor: the owner of a sleep, the budget of a
  test, the report of a late charge, the sleep of a thread with no owner, and the poll exemption.

### Modified Capabilities

None.

## Impact

- A test is charged only for the sleeps of its own thread and of the threads it started, so a
  thread of another test can no longer fail it. A test whose own thread sleeps past
  `REAL_SLEEP_BUDGET_SECONDS` fails at its teardown, as it does today.
- A thread gets the owner of the thread that starts it, so a thread that a leaked thread starts is
  charged to the test of the leaked thread, and not to the test that runs at that time.
- A thread that a test started and did not stop is charged to that test, and the session fails at
  its end when the charge passes the budget, with the nodeid of the owner test and the name of the
  thread in the message. A thread that no test started charges nothing and is reported for nothing.
- Files: `tests/support/sleep_budget.py`, `tests/conftest.py`,
  `tests/invariants/test_hermetic_floor.py`, `docs/TESTING.md`.
- No path under `src/` changes, so the product code and the CLI output are the same.
- The inner `pytester` sessions of `tests/invariants/test_hermetic_floor.py` run in the process of
  the outer test, so the window of a test is a stack: the inner test charges its own sleeps and the
  outer test keeps the total it had before the inner session.

## Feasibility

- The defect is in the code at `origin/main` (`0e76209b9`). `charge` adds every sleep to one
  process-wide total (`tests/support/sleep_budget.py:24-35`), the audit hook calls it for the
  `time.sleep` of every thread (`tests/conftest.py:835-841`), and `refuse_real_sleeps` measures the
  difference of that total around the test (`tests/conftest.py:860-870`). The docstring of the
  module says so: "The audit hook runs for the `time.sleep` of every thread"
  (`tests/support/sleep_budget.py:9-10`).
- The charge of another thread was reproduced on the base with the Python 3.14.10 of the checkout: a
  probe that adds an audit hook on `time.sleep` calling `charge`, reads `charged_seconds()`, starts
  a `Thread` that sleeps 0.3 s and joins it, printed `charged to the running test: 0.3 s`.
- The audit hook runs in the thread that makes the sleep, so `threading.current_thread()` in it
  names the sleeping thread. A probe on Python 3.14.10 printed
  `sleep 0.3 thread leaky owner test_a` for a wrapped `Thread.start` and
  `sleep 0.01 thread ThreadPoolExecutor-0_0 owner test_b` for a `ThreadPoolExecutor`, so one wrap of
  `threading.Thread.start` covers the threads a test starts through either.
- A `weakref.WeakKeyDictionary` takes a `threading.Thread` as its key, and a running thread keeps
  its `Thread` object alive through `threading._active`, so an owner is not lost while its thread
  runs. The same probe held both owners in one.
- `pytest.fail` in the teardown of a session-scoped fixture reports one error at the teardown of the
  last test of the session: a probe on pytest 9.2.0 printed `2 passed, 1 error` and
  `ERROR at teardown of test_b`, so the session-end check of this change is assertable in a
  `pytester` session.
- `docs/TESTING.md:90` allows a patch of a stdlib object as the fallback for a stdlib edge, and no
  test or guard patches `threading.Thread.start` today (`git grep -n "Thread.start" tests/ src/`
  prints nothing).
- The failing test of the report makes no real sleep. The issue records a run of it alone with a hook
  on `time.sleep` that printed no call, and the test carries no `@pytest.mark.real_sleep`
  (`tests/roadmap/test_roadmap_resolve_eval.py:99-114`). The floor is therefore the only place that
  can charge the 0.27 s of the shard run.

## Existing Tool Considered

The alternatives check of 2026-12-08 in the issue body gives the verdict `none`: no open, maintained
tool charges a sleep to the thread that made it. `pytest-timeout` stops a test at a wall-clock
deadline, `pytest-xdist` spreads tests over worker processes, and `pytest-threadleak` and
`pytest-leaks` report a thread that outlives a test but hold no sleep accounting. The floor is
project code (#4669, #6696), so this change builds it. Written cost: about 60 lines in
`tests/support/sleep_budget.py` and `tests/conftest.py`, about 30,000 tokens to build, keep and fix
until the suite is green, and about 1 hour of elapsed time.

The change deletes the process-wide counter `_CHARGED_SECONDS` of
`tests/support/sleep_budget.py:24` and the `before` and `slept` arithmetic of
`tests/conftest.py:860-870`, which the per-test window replaces.
