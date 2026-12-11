# test-real-sleep-budget Specification

## Purpose

How the real-sleep floor of the test harness (`tests/support/sleep_budget.py`, `tests/conftest.py`)
charges a real `time.sleep` and a `clock.sleep_async` to the test that started the thread that made
it, so a thread that a test leaks fails that test and not the test that happens to run later.

## Requirements

### Requirement: A sleep is charged to the test that started the thread

The real-sleep floor SHALL charge each real `time.sleep` and each `devops_cli.clock.sleep_async`
to the test that started the thread that made it, and SHALL keep the charge of each test apart from
the charge of every other test.

#### Scenario: A thread of an earlier test sleeps while a later test runs
- **WHEN** a `pytester` session with the floor runs a test that starts a thread which sleeps 0.3 s while the next test of the session runs
- **THEN** the next test passes, and `charged_seconds()` of that test is 0.0

#### Scenario: A thread of the test itself sleeps
- **WHEN** a `pytester` session with the floor runs a test that starts a thread which sleeps 0.3 s while the test runs
- **THEN** the charge of that test is 0.3 s

#### Scenario: A thread that a leaked thread starts
- **WHEN** a `pytester` session with the floor runs a test that starts a thread, and that thread starts a child thread which sleeps 0.3 s while the next test runs
- **THEN** the child thread keeps the owner of the thread that started it, so the sleep charges the first test, and `charged_seconds()` of the next test is 0.0

### Requirement: A test whose own thread sleeps past the budget fails

The floor SHALL fail a test at its teardown when the real sleep that the test and the threads it
started made passes `REAL_SLEEP_BUDGET_SECONDS`, unless the test carries `@pytest.mark.real_sleep`.

#### Scenario: The thread of the test sleeps 0.3 s
- **WHEN** a `pytester` session with the floor runs a test whose own thread sleeps 0.3 s, with `REAL_SLEEP_BUDGET_SECONDS` at 0.25
- **THEN** the session reports one error at the teardown of that test, and the message names the 0.30 s sleep and the 0.25 s budget

#### Scenario: A thread that the test started sleeps 0.3 s
- **WHEN** a `pytester` session with the floor runs a test that starts a thread which sleeps 0.3 s and joins it, with `REAL_SLEEP_BUDGET_SECONDS` at 0.25
- **THEN** the session reports one error at the teardown of that test, and the message names the 0.30 s sleep and the 0.25 s budget

### Requirement: A charge that arrives after its owner test ended fails the session

The floor SHALL record each charge that arrives after the test that owns the sleeping thread ended,
and SHALL fail the session at its end when the charge of an owner test passes
`REAL_SLEEP_BUDGET_SECONDS`, with the nodeid of that test and the name of the thread in the message.

#### Scenario: A leaked thread charges over the budget after its owner test ended
- **WHEN** a `pytester` session with the floor runs a test that starts a thread which sleeps 0.3 s while the next test runs, with `REAL_SLEEP_BUDGET_SECONDS` at 0.25
- **THEN** the session reports one error at its end, and the message names the nodeid of the first test and the name of the thread

#### Scenario: A late charge within the budget fails nothing
- **WHEN** a `pytester` session with the floor runs a test that starts a thread which sleeps 0.01 s while the next test runs, with `REAL_SLEEP_BUDGET_SECONDS` at 0.25
- **THEN** the session reports no error

#### Scenario: A late charge of an earlier session adds nothing to a later session
- **WHEN** two `pytester` sessions with the floor run in one process with the same nodeids, the first with a late charge of 0.3 s and the second with a late charge of 0.01 s
- **THEN** the first session reports one error at its end, and the second session reports no error

### Requirement: A sleep of a thread that no test started charges no test

The floor SHALL charge no test for a sleep of a thread that no test started, and SHALL report no
failure for it.

#### Scenario: A thread that no test started sleeps
- **WHEN** a `pytester` session with the floor runs a test while a thread that `threading.Thread.start` did not start, such as a thread of `_thread.start_new_thread`, sleeps 0.3 s
- **THEN** `charged_seconds()` of the running test is 0.0, and the session reports no error

### Requirement: A poll of `wait_until` is charged nothing

The floor SHALL charge nothing for a real sleep that the current thread makes inside a poll of
`wait_until`, because the poll waits for another thread (#6696).

#### Scenario: A poll sleeps past the budget
- **WHEN** a `pytester` session with the floor runs a test whose `wait_until` polls with `POLL_INTERVAL_SECONDS` at 0.3 and no `@pytest.mark.real_sleep`
- **THEN** the test passes and the session reports no real-sleep failure

### Requirement: Thread polling under ClockFake does not advance simulated time
`wait_until` and `wait_while_running` in `tests/support/waits.py` SHALL yield using `threading.Event().wait(POLL_INTERVAL_SECONDS)` inside `poll_sleep()` so polling another thread or process does not advance `ClockFake` / `time-machine` or charge the real-sleep budget.

#### Scenario: wait_until under ClockFake preserves simulated time
- **WHEN** `tests/server/test_service_shared_state.py::test_wait_until_does_not_shift_fake_clock_while_polling` runs `wait_until` for 5 polls with the `clock` fixture installed
- **THEN** `datetime.now(UTC).timestamp()` stays unchanged and `clock.waits` stays empty
