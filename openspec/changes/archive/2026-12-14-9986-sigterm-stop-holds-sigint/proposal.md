# Proposal: #9986

## Why

#9979 (#9816, #9818) makes `SigtermExport` run the stop of the recorded children on the main thread. A Ctrl+C during that stop raises `KeyboardInterrupt` in it (#9986):

- In the stop grace, the handler then sets `SIG_DFL` and sends SIGTERM again at once. A child that ignores SIGTERM gets no SIGKILL, and its private folder stays.
- In the wait for the export, the interrupt skips `SIG_DFL` and the reset of `_STOP_RUNNING`. A process that goes on, such as the REPL of `devops ai chat`, then ignores each later SIGTERM.

## What Changes

- `SigtermExport._stop` holds SIGINT from its start until it has sent SIGTERM again. It sends a held SIGINT again only when the process lives on.
- The SIGINT hold of `run_subprocess` (#8955) moves from `core/process.py` to `core/sigint_hold.py` as `SigintHold`, so the handler uses it in a process that never loaded the process seam.
- The signal recorder of `tests/telemetry/test_sigterm_export.py` sets the handler of a signal other than SIGTERM for real.
- The fault requirement says that a later call of the handler, not a later SIGTERM, runs the stop again: the handler sets `SIG_DFL` first.
- The module docstring no longer says that the export flush always ends before the wait of the handler: a flush that first waits for another flush can run past it.

## Capabilities

- Modified: `subprocess-environment`.

## Impact

- A Ctrl+C during a SIGTERM stop waits for the end of the stop: the longer of the 5 s export wait and the 6 s grace with the SIGKILL and the removal of the folders. Both count from the start of the stop. SIGKILL still ends the process at once.
- `uninstall_sigterm_export` also clears the guard, so a fault that left it set does not reach the next test.
- The change fits one pull request.

## Feasibility

- Two new tests failed on main: a SIGINT during the stop of a child that ignores SIGTERM, in a fresh interpreter, left the child alive and the folder kept; a real SIGINT during the wait for the export raised `KeyboardInterrupt` and left the guard set. Both pass with the change.
- `uv run pytest tests/telemetry/test_sigterm_export.py tests/core/test_process_contract.py tests/core/test_process.py tests/roadmap/test_attempt_kill.py`: 129 passed.

## Existing Tool Considered

The pattern of the Python signal documentation: a SIGINT handler that records the signal and raises nothing. devops-cli already has it in `run_subprocess`; this change shares it. No tool to add.
