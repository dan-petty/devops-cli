# Proposal: #11359

## Why
`test_run_agent_hook_install_timeout_by_ends_returns_timeout` fails at times on a busy computer (#11359). It gives `run_agent` 100 ms of real time and then runs real git commands. When these commands take more than 100 ms, `run_agent` never calls `pre-commit`.

## What Changes
The change `11320-hook-install-timeout-clock` in the same pull request freezes the wall clock of this test. This item adds no other change. Only a test changes, so the change has no spec delta.

The change fits one pull request.

## Capabilities
None. `run_agent` keeps its behavior.

## Impact
The test gives the same result at each load.

## Feasibility
**Premise verdict:** holds

- The premise and its proof are the same as those of #11320: with git commands that take 200 ms longer, the test on `main` fails with `assert 0 == 1`.
- The test still proves both facts that this item asks for. `pre-commit install` gets a time limit below 1 s (0.1 s), and the report has `FailureClass.TIMEOUT`.

## Existing Tool Considered
`time-machine`, through the `clock` fixture in `tests/support/fakes/clock.py`. The change builds nothing.
