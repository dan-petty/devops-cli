# Proposal: #9991

## Why
`_remove_private_tmpdirs` in `src/devops_cli/core/process.py` looped over `_PRIVATE_TMPDIRS.copy().values()` and called `folder.cleanup()` directly, so an `OSError` (such as `ENOTEMPTY`) on one folder aborted the loop and leaked all remaining private temporary folders.

## What Changes
- Attempt `folder.cleanup()` on every recorded private temporary folder in `_remove_private_tmpdirs` (`src/devops_cli/core/process.py`), recording the first `OSError` and re-raising it after every folder has been attempted.
- Add a regression test in `tests/core/test_process_contract.py` verifying that an `ENOTEMPTY` failure on the first folder still removes the second folder and re-raises the error.

## Capabilities
- `subprocess-environment`: best-effort removal of all private temporary folders with error reporting.

## Impact
- `src/devops_cli/core/process.py`, `tests/core/test_process_contract.py`.

## Feasibility
Confirmed against `src/devops_cli/core/process.py:979-985`.

## Existing Tool Considered
Python's `tempfile.TemporaryDirectory.cleanup` already handles permission resets and missing entries; catching per-folder `OSError` around the loop takes about 2k tokens and 10 minutes.
