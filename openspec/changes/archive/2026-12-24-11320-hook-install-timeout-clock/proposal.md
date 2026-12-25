# Proposal: #11320

## Why
`test_run_agent_hook_install_timeout_by_ends_returns_timeout` sets `request.ends` to 100 ms after the current time (#11320). `run_agent` runs real git commands before it installs the hooks. On a slow host these commands use the 100 ms, and `run_agent` returns before it calls `pre-commit`. The test then fails with `assert 0 == 1`, although the code is correct.

## What Changes
The test uses the `clock` fixture, which freezes the wall clock. The git commands then use none of the 100 ms, and `pre-commit install` gets a time limit of exactly 0.1 s. The test asserts that value. Only a test changes, so the change has no spec delta.

The change fits one pull request. The same pull request delivers #11359, which reports the same test.

## Capabilities
None. `run_agent` keeps its signature and its behavior.

## Impact
The result of the test does not depend on the load of the host.

## Feasibility
**Premise verdict:** holds

- A `git` wrapper on `PATH` that waits 200 ms before each command makes the test on `main` fail with `assert 0 == 1`. With the frozen clock, the test passes with the same wrapper.
- On one core that 8 busy loops share with the test, the test on `main` fails in 20 of 20 runs. With the frozen clock, it passes in 20 of 20 runs.
- `_seconds_left` in `src/devops_cli/roadmap/phases/agent.py` reads `datetime.now(UTC)`. `time-machine` 3.6.0 freezes that call.
- The process fake compares its `delay` of 0.5 s with the time limit of the call and raises `TimeoutExpired` (`tests/support/fakes/process.py`). It reads no clock.

## Existing Tool Considered
`time-machine` freezes the wall clock, and the `clock` fixture in `tests/support/fakes/clock.py` starts it. The change builds nothing and deletes no other code.
