# Proposal: #8521

## Why
`run_subprocess_async` and `ProcessRunner.run_async` have no product callers after #8042 deleted the CI async runner. Meanwhile, `prepare_tool_cmd` and `prepare_cmd` inject `--preview-features malware-check,check-command` into dry-run plans and `ProcessFake` even though `DefaultProcessRunner.run` passes commands unchanged and `pyproject.toml` already configures preview features for `uv` (without `audit-command`).

## What Changes
- Remove `run_subprocess_async`, `ProcessRunner.run_async`, `DefaultProcessRunner.run_async`, `ProcessFake.run_async`, `GitRecording.run_async`, and async-only process group stop helpers (`_wait_for_group_exit_async`, `_kill_leader_async`, `_escalate_async`, `_reap_after_kill_async`, `_terminate_process_group_async`, `_spawn_under_stop`, `_communicate_or_stop_group`, `_is_invalid_pgid`).
- Remove `prepare_tool_cmd`, `prepare_cmd` on `ProcessRunner`/`DefaultProcessRunner`/`ProcessFake`/`GitRecording`, and preview-feature injection from `commands/uv.py`, `commands/test_cmd.py`, and `ProcessFake.run`.
- Add `"audit-command"` to `[tool.uv] preview-features` in `pyproject.toml`.
- Move `test_subprocess_telemetry_masks_secrets_in_error_sample` to `tests/core/test_process_contract.py` as a synchronous `run_subprocess(cmd, check=True)` test, add `uv` to `LIVE_ALLOWLIST`, and remove async/preview tests and obsolete helpers.

## Capabilities
- `subprocess-environment`: Remove async entry-point requirements from `ProcessFake`, child recording, and stop refusal.
- `subprocess-spans`: Scope subprocess span telemetry requirement to `run_subprocess`.
- `command-dry-run-class`: Align `uv` and `test run` request plans with the real argument list without `--preview-features`.

## Impact
`src/devops_cli/core/process.py`, `src/devops_cli/commands/uv.py`, `src/devops_cli/commands/test_cmd.py`, `pyproject.toml`, `ARCHITECTURE.md`, `docs/TESTING.md`, and process/command tests.

## Feasibility
Confirmed all prerequisites (#8042, #8401, #8514) are merged on `origin/main` and verified `run_subprocess(cmd, check=True)` records `subprocess.error_sample`. Keep `DEFAULT_SHELL_STOP_POLL_SECONDS` because sync `_wait_for_children_to_end` uses it.

## Existing Tool Considered
The alternatives check of 2026-12-05 records `not-applicable`: class refactor, no model call, tool none found. Deleting unused async code and preview glue has lower cost than maintaining an unused path or porting it to anyio.
