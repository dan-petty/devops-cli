# Proposal: #10005

## Why
`_raise_killed` in `src/devops_cli/roadmap/attempt_kill.py` ran `_stop_seam_children(signal.SIGTERM)` on the main thread without a `SigintHold`, so a `Ctrl+C` (`SIGINT`) arriving during child teardown could raise `KeyboardInterrupt` and abort stopping worker-thread children before `AttemptKilled` was raised.

## What Changes
- Wrap `_stop_seam_children(signal.SIGTERM)` in `_raise_killed` (`src/devops_cli/roadmap/attempt_kill.py`) with `SigintHold.start()` and `hold.restore()` in a `finally` block so `SIGINT` does not cut child cleanup short before `raise AttemptKilled`.
- Add `test_sigint_during_attempt_stop_does_not_interrupt_child_cleanup` in `tests/roadmap/test_attempt_kill.py`.

## Capabilities
- `roadmap-attempt-evaluation`: hold `SIGINT` during `_raise_killed` child cleanup.

## Impact
- `src/devops_cli/roadmap/attempt_kill.py`, `tests/roadmap/test_attempt_kill.py`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/attempt_kill.py:86` and `src/devops_cli/telemetry/sigterm_export.py:286`.

## Existing Tool Considered
Reuses the existing `SigintHold` helper (`src/devops_cli/core/sigint_hold.py`); wiring it into `_raise_killed` takes under 2k tokens and 10 minutes.
