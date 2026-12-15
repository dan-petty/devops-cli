# Proposal: #10004

## Why
When a parent process already ignores `SIGINT` (`signal.SIG_IGN`), `SigintHold.start()` in `src/devops_cli/core/sigint_hold.py` installed a Python signal handler (`hold._note`) while `run_subprocess` started a child. POSIX resets caught handlers to `SIG_DFL` on `exec()`, so children lost `SIG_IGN` and were terminated by `Ctrl+C` sent to the process group.

## What Changes
- Return a no-op `SigintHold` from `SigintHold.start()` when `signal.getsignal(signal.SIGINT)` is `signal.SIG_IGN`, keeping `SIG_IGN` intact in both parent and child processes.
- Add `tests/core/test_sigint_hold.py` verifying that a child started via `run_subprocess` inherits `SIG_IGN`.

## Capabilities
- `process-seam`: `SigintHold` preserves `SIG_IGN` across child `exec()`.

## Impact
- `src/devops_cli/core/sigint_hold.py`, `tests/core/test_sigint_hold.py`.

## Feasibility
Confirmed against `src/devops_cli/core/sigint_hold.py:39`.

## Existing Tool Considered
Python's `signal` stdlib is already used; checking `previous == signal.SIG_IGN` takes under 2k tokens and 10 minutes.
