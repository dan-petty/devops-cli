# Proposal: Use devops gh in the failed-check log hint

## Issue

Closes #7224.

## Why

The failed-check warning in `src/devops_cli/commands/pr.py` instructs users and agents to run bare `gh run view --log-failed <run_id>`, which violates AGENTS.md rule 7 and is denied by `.claude/settings.json`.

## What Changes

- Add `failed_check_log_hint` to `PrMessages` in `src/devops_cli/lang/en/messages.py` with `"Inspect failed job logs via: devops gh run view --log-failed {run_id}"`.
- Update `_handle_monitor_exit` in `src/devops_cli/commands/pr.py` to format `MESSAGES.pr.failed_check_log_hint` instead of a bare `gh run view` string literal, and emit the same hint from `_render_merge_readiness` for `devops pr check-readiness` when a check fails.
- Add tests in `tests/commands/test_pr.py` verifying that both `devops pr monitor` and `devops pr check-readiness` print `devops gh run view --log-failed <run_id>` and never bare `gh run view`.

## Capabilities

### Modified Capabilities

- `pr-merge-readiness`: Failed-check warnings from `devops pr monitor` and `devops pr check-readiness` use `MESSAGES.pr.failed_check_log_hint` with `devops gh run view --log-failed <run_id>`.

## Impact

- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/commands/pr.py`
- `tests/commands/test_pr.py`
