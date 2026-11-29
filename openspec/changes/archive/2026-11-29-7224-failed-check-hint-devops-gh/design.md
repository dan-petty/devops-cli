# Design: Use devops gh in the failed-check log hint

## Context

Issue #7224 replaces the bare `gh run view --log-failed <run_id>` warning in `src/devops_cli/commands/pr.py` with a catalog message naming `devops gh run view --log-failed <run_id>` for both `devops pr monitor` and `devops pr check-readiness`.

## Decisions

1. **Name `devops gh run view --log-failed <run_id>` in the hint**:
   - Chosen: `devops gh run view --log-failed <run_id>`. AGENTS.md rule 7 forbids bare `gh`, `.claude/settings.json` denies `Bash(gh *)`, and `devops gh` passes through the GitHub CLI flags with safety wrappers.
   - Rejected: Bare `gh run view` (forbidden by repository rules) or a new PR-specific wrapper command (duplicates `devops gh`).
2. **Store the template in `MESSAGES.pr.failed_check_log_hint`**:
   - Chosen: Add `failed_check_log_hint` to `PrMessages` in `src/devops_cli/lang/en/messages.py` and share it across `_handle_monitor_exit` (`pr monitor`) and `_render_merge_readiness` (`pr check-readiness` on `BlockerKind.CHECKS_FAILING`).
   - Rejected: Hardcoding a literal string in `pr.py` (duplicates strings outside `MESSAGES.pr`).
3. **Keep `<run_id>` placeholder when no run ID is available**:
   - Chosen: Pass `run_id="<run_id>"` rather than parsing the check `link` URL, because check payloads do not guarantee a uniform workflow run ID field.
   - Rejected: Parsing run IDs from HTML URLs (adds fragile URL assumptions).
