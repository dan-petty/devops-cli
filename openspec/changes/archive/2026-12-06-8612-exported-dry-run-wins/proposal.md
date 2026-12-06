# Proposal: #8612

## Why
When `DEVOPS_CLI_DRY_RUN=true` is exported and the user runs a command carrying `--confirm` or `--plan` (such as `devops roadmap implement --repo example/roadmap --item 7 --confirm`), `_build_forwarded_args` in `src/devops_cli/core/command_resolver.py` unconditionally inserted `--dry-run`. The command's shared `_one_mode` check then counted both `--dry-run` and `--confirm` (or `--plan`) and exited 1 instead of running the dry-run path.

## What Changes
- Teach `_build_forwarded_args` and `resolve_proxy_dry_run` (`_has_active_mode_flag`) in `src/devops_cli/core/command_resolver.py` not to inject `--dry-run` when an active mode flag (`--dry-run`, `--plan`, or `--confirm`) is already present in the command's own arguments.
- Replace the `is_dry_run` monkeypatch in `test_the_dry_run_state_skips_the_job_even_when_confirm_is_given` (`tests/roadmap/implement/test_roadmap_implement_outside.py`) with `env={"DEVOPS_CLI_DRY_RUN": "true"}`.
- Add unit and CLI regression tests in `tests/commands/test_global_dry_run.py` for `_build_forwarded_args` and `_one_mode` under `DEVOPS_CLI_DRY_RUN=true`.

## Capabilities
- `command-dry-run-class`: Preserve explicit `--dry-run`, `--plan`, and `--confirm` flags without injecting a conflicting `--dry-run` during proxy dry-run forwarding.

## Impact
- `src/devops_cli/core/command_resolver.py`
- `tests/commands/test_global_dry_run.py`
- `tests/roadmap/implement/test_roadmap_implement_outside.py`

## Feasibility
Confirmed against `src/devops_cli/core/command_resolver.py`, `src/devops_cli/commands/roadmap_shared.py`, `tests/commands/test_global_dry_run.py`, and `tests/roadmap/implement/test_roadmap_implement_outside.py` on `origin/main` (`78bb16ddd`).

## Existing Tool Considered
Reused Click option metadata (`leaf_cmd.params` / `leaf_ctx.params`) and existing `_build_forwarded_args` and `_one_mode`; no external tool or library is needed.
