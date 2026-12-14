# Proposal: Import implement_pull lazily and include import time in command duration (#9222)

## Why

Every `devops gh` and `devops pr` invocation imports `devops_cli.roadmap.implement.implement_pull` at module import time even though only `pr ready` and `pr check-readiness` call it, adding ~829 ms and ~850 modules to `devops gh`. Meanwhile `_delegate` in `main.py` starts `start_time` after module import and Click command construction, hiding import overhead from `devops_cli_command_duration_seconds`.

## What Changes

- Move `Answer`, `draft_readiness`, and `read_draft` imports from module top-level in `src/devops_cli/commands/pr.py` into `_validate_pr_ready` and `check_readiness`, keeping `Draft` under `TYPE_CHECKING`.
- Start `start_time = time.perf_counter()` in `devops_cli.main._delegate` before `import_module` and `typer.main.get_command`, while keeping help queries returning before duration recording.
- Add tests verifying `gh` and `pr` imports skip `implement_pull`, `_delegate` duration includes import time, and help queries record no duration.
