# Design: Lazy import of implement_pull and import-inclusive command duration (#9222)

## Decisions

- Keep the eager `pr` sub-app registered in `commands/gh.py` so the command resolver, MCP generator, and docs generator stay unchanged.
- Use function-level imports inside `_validate_pr_ready` and `check_readiness` and import `Draft` under `TYPE_CHECKING`.
- Capture `start_time` before `import_module` in `main._delegate` while preserving the early return for help queries.
