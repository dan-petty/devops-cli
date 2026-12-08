# Design

## Context

See `proposal.md` for why the change is necessary. The floor it changes today:

- `tests/support/sleep_budget.py` holds one process-wide total, `_CHARGED_SECONDS` (line 24), which
  `charge` adds to (lines 28-35) and `charged_seconds` returns (lines 38-41). A poll of `wait_until`
  is exempt through the thread-local depth of `poll_sleep` (lines 44-58), which
  `tests/support/waits.py:63` enters around each poll.
- `tests/conftest.py` installs the PEP 578 audit hook once, for the events `time.sleep` and
  `devops_cli.clock.sleep_async` (lines 826-843), and the autouse fixture `refuse_real_sleeps`
  measures the total around each test and fails the test past the budget (lines 852-870).
- The audit hook runs in the thread that raises the event, so `threading.current_thread()` inside it
  names the sleeping thread. A probe on Python 3.14.10 printed `sleep 0.3 thread leaky` for a
  thread named `leaky`.
- One xdist worker is one process with many tests, so a thread that a test starts and does not stop
  runs during the tests that follow it in that worker.
- `_run_with_floor` (`tests/invariants/test_hermetic_floor.py:101`) runs an inner `pytester` session
  in the process of the outer test, so the floor of the inner session and the floor of the outer
  session are one module in one process.

## Goals / Non-Goals

**Goals:**

- Charge a sleep to the test that started the thread that made it, and keep each test's total apart.
- Keep the budget of a test for the sleep of its own thread and of the threads it started.
- Report a charge that arrives after its owner test ended, at the end of the session.
- Charge no test for a sleep of a thread that no test started.
- Keep the poll exemption and the nesting of an inner `pytester` session inside an outer test.

**Non-Goals:**

- Stop the leaked thread of the shard 2 run. No run names it yet; the report of this change names
  it, and a later item stops it at its source.
- A budget per thread. The budget stays one per test.
- A marker or an option that excuses a late charge.
- Any change under `src/`. The product code and the CLI output are the same.

## Decisions

### The owner of a thread is recorded at `threading.Thread.start`

`tests/conftest.py` replaces `threading.Thread.start` once per process with a function that records
the owner of the thread that calls `start` (`owner_of_current_thread()`) as the owner of the new
thread, then calls the original. The main thread of a test is owned through `begin_test`. A thread
that a leaked thread starts therefore keeps the owner of the leaked thread, and a thread that has no
owner starts threads that own nothing. The map is keyed by the
`Thread` object in a `weakref.WeakKeyDictionary`. One wrap covers `threading.Thread`, each subclass
and `ThreadPoolExecutor`, whose workers are plain `Thread` objects: a probe printed
`sleep 0.01 thread ThreadPoolExecutor-0_0 owner test_b`.

### The window of a test is a stack, and the test's own thread is owned by the test

`begin_test(nodeid)` pushes a window on a stack, records the calling thread as owned by the test,
and keeps the owner it replaced. `end_test` pops the window and puts the earlier owner back.
`charge` adds to the open window of the owner of the sleeping thread, at any level of the stack,
and records a late charge only when no open window has that nodeid. The stack is what makes an
inner `pytester` session safe: the inner session's fixture opens its own window and closes it, and
the outer test keeps the total it had. A thread of the outer test that sleeps while an inner test
runs is charged to the outer test, whose window is still open, and not to the late ledger.

### A late charge is kept by nodeid and checked at the end of the session

`take_late_charges(nodeids)` removes and returns `{nodeid: (seconds, thread name)}` for the given
nodeids. `refuse_real_sleeps_session` calls it after its `yield` with the nodeids of
`request.session.items`, and fails the session for each owner nodeid whose charge passes
`REAL_SLEEP_BUDGET_SECONDS`. An inner `pytester` session shares the module with the outer session,
so the check reads only the nodeids of its own session. `begin_test(nodeid)` also drops an earlier
late charge of its nodeid. Two inner sessions of one xdist worker can use the same nodeid, such as
`test_inner.py::test_a_starts_a_thread_that_outlives_it`, and the late charge of the first session
must not add to the late charge of the second.

### The failure stays in the conftest with `pytest.fail`

`tests/support/sleep_budget.py` holds the ledger and no failure; `tests/conftest.py` raises, as
`refuse_real_sleeps` does today (`tests/conftest.py:866`). A support module stays free of pytest
state, and one place holds the wording of a floor failure.

### A thread with no owner charges no test

`charge` returns early when no test owns the sleeping thread. A thread that started before the
session, such as a thread of a plugin, is nobody's leak, so it fails nobody and is reported for
nothing. A thread that starts while no window is open, such as at collection or in the setup of a
session-scoped fixture, also has no owner.

An inner `pytester` session runs while the window of the outer test is open, so a thread that the
inner session starts at collection is owned by the outer test. The case of a thread with no owner
therefore starts its thread with `_thread.start_new_thread`, which does not go through
`threading.Thread.start`. `threading.current_thread()` in the audit hook then returns a
`_DummyThread` that no test owns.

### The owner is recorded before the original `start` runs

`Thread.start` waits for the new thread to set its started event, and the new thread can reach
`run` before `start` returns, so a thread that sleeps at once would charge nothing if the owner
were recorded after the call. The wrapper removes the owner again when the original raises, so a
thread that never starts owns nothing.

## Rejected alternatives

- Key the owner map by `thread.ident`. The interpreter can give the number of a finished thread to a
  new thread, and a sleep of that new thread would then be charged to the owner of the dead one. The
  `Thread` object is unique for the life of its thread, and `threading._active` keeps it alive while
  the thread runs, so a `WeakKeyDictionary` keyed by the object loses no owner that still sleeps.
- Record the owner from the `_thread` start audit event. On Python 3.14.10 that event is
  `_thread.start_joinable_thread`, and its arguments are the bound method `Thread._bootstrap`, a
  stack size and a `_thread._ThreadHandle` whose `ident` is still 0 when the event fires: a probe
  printed `['method', 'int', '_ThreadHandle']` and `<_thread._ThreadHandle object: ident=0>`. The
  event names the thread only through the `__self__` of the private method `Thread._bootstrap`,
  which a later Python can change, and gives no ident.
- Record the running test as the owner of each new thread. A leaked thread of test A that starts a
  thread while test B runs would then give that new thread to test B, and the sleep of the new thread
  would fail B. The owner of the thread that calls `start` is the right owner. The case
  `test_a_thread_started_by_a_leaked_thread_charges_its_owner_test` pins it.
- Charge only the main thread of the test and drop the sleeps of the other threads. A leak then
  costs no test and stays invisible, which is the state this change repairs.
- Fail a test at its teardown when it leaves a live thread. Many tests keep a daemon thread of a
  fake server alive on purpose (`tests/support/fakes/valkey.py:218`,
  `tests/support/fakes/jev.py:195`), so the floor would fail tests that sleep nothing.
- Drop a charge that arrives after its owner test ended. The leaked thread then never fails a test,
  and the defect stays hidden.
- One `_CURRENT` nodeid variable instead of a stack of windows. `_run_with_floor`
  (`tests/invariants/test_hermetic_floor.py:101`) runs the inner session in the outer test's
  process, so the inner fixture's setup would clear the outer test's owner and total, and the outer
  test's own sleeps would be charged to no test.
- Raise from `pytest_sessionfinish`. pytest reports an exception in that hook as an internal error
  of the run. A session-scoped fixture's teardown reports one error at the teardown of the last test
  of the session: a probe on pytest 9.2.0 printed `2 passed, 1 error` and
  `ERROR at teardown of test_b`, which a `pytester` session can assert.

## Risks / Trade-offs

- A real leak in the suite now fails the session, so `make test` may report the thread of the shard 2
  failure. → The message names the owner test and the thread, and the pull request stops that thread
  at its source.
- The session-end error lands at the teardown of the last test of the worker, not at the item of the
  owner. → The message names the nodeid of the owner, so the run still names the test to fix.
- A thread that a test starts but that belongs to the product, such as a Service worker that the
  test leaves running on purpose, is charged to that test when it sleeps past its teardown. → That
  charge is the leak this change reports. `@pytest.mark.real_sleep` does not excuse it (next
  item), so the test stops the thread at its teardown.
- A worker of a pool that outlives the test that started it, such as a cached
  `ThreadPoolExecutor`, is owned by that test, and a later test that gives work to the worker
  charges the sleep of that work to the first test. → A pool that crosses tests is process-wide
  state that the floor resets after each test, so the report of such a charge names a pool that
  the reset misses, and the pull request resets it.
- `@pytest.mark.real_sleep` excuses the budget of the test it marks, and not a charge that arrives
  after that test ended. → A marked test that leaks a sleeping thread still fails the session at its
  end, and the message names the thread, so the pull request stops it at its source.
- The wrapper adds one dictionary write per thread start and one lookup per charged sleep. → No
  test fails on its time (`docs/TESTING.md`, Run time), and `make test` measures the run.
- The window opens at the setup of `refuse_real_sleeps`, so a sleep of an earlier fixture's setup is
  charged to no test, as today's `before` reading does. → No change of coverage.

## Open Questions

- Which thread charged the 0.27 s of the shard 2 run is unknown until a run reports it. The report
  names the owner test and the thread, and a later item stops that thread at its source.
