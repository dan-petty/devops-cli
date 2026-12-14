# Proposal: Label subprocess metrics with the git or gh operation (#9221)

## Why

The roadmap Service runs ~390,000 `git` and ~17,000 `gh` subprocesses per day, but `devops_cli_subprocess_duration_seconds` and `subprocess.<bin>` spans carry no subcommand label, preventing attribution of hot operations without leaking raw arguments.

## What Changes

- Add closed `CONST_SUBPROCESS_GIT_OPERATIONS`, `CONST_SUBPROCESS_GH_OPERATIONS`, `CONST_GIT_GLOBAL_VALUE_FLAGS`, and `CONST_SUBPROCESS_OPERATION_OTHER` constants in `src/devops_cli/config/constants.py`.
- Add `subprocess_operation(cmd)` in `src/devops_cli/core/process.py`, attach `subprocess.subcommand` to span attributes and `op` to `SUBPROCESS_DURATION` for `git` and `gh` only.
- Update `SUBPROCESS_DURATION` description in `src/devops_cli/telemetry/instruments.py` and regenerate `docs/TELEMETRY.md`.
- Add unit tests in `tests/core/test_process.py`.
