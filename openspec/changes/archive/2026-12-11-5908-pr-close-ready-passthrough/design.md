# Design: pr close and pr ready pass gh arguments (#5908)

## Decisions

1. **Passthrough via Click `ctx.args`**: Give `close_pr` and `ready_pr` `context_settings={"allow_extra_args": True, "ignore_unknown_options": True}` and pass `ctx.args` to `pr_close_args`, `plan_pr_close`, `plan_pr_ready`, `mark_ready`, and `mark_draft` unchanged and in order.
2. **Refused non-`gh` flags on `pr ready`**: Remove `--monitor`/`-m` and `--force`/`-f` from `ready_pr`. Before any `gh` call, inspect `ctx.args` and exit 2 with a usage error if any token is `-m`, `--monitor`, `-f`, or `--force` (or `--monitor=`/`--force=`). Remove `--force` hint text from `_validate_pr_ready` and docstrings.
3. **`--undo` routes through `mark_draft`**: When `--undo` is in `ctx.args`, `ready_pr` skips `_read_pr_to_ready` and `_validate_pr_ready` and calls `mark_draft` (passing any extra tokens other than `--undo`).
4. **Rename `pr update` to `pr update-branch`**: Rename the Typer command (`@app.command("update-branch")`), the MCP exposure row `("pr", "update-branch")` in `src/devops_cli/config/constants.py`, and the MCP tool wrapper `pr_update_branch` in `src/devops_cli/ai/mcp/server.py`. Update `docs/SDLC.md`, all three `devops-pr-ci` skill files, `tests/commands/test_pr_update.py`, and generated docs.
5. **Remove REST fallbacks in `pr create` and `pr edit`**: Delete `_fallback_create_pr`, `_fallback_patch_pr`, and unused helpers from `src/devops_cli/commands/pr.py` so `gh` is the single write path.
