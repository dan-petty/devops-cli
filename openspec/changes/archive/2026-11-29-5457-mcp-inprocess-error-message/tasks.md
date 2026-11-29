# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for returned exception messages, masking before 200-character truncation, and tool/class warning logging
  - Verification: `$ uv run pytest tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_dispatch_logging.py`
- [x] 1.2 Update `InProcessDispatcher._dispatch_typer` in `src/devops_cli/ai/mcp/dispatcher.py` to format masked bounded messages and emit warning logs
  - Verification: `$ uv run pytest tests/ai/mcp/test_mcp_dispatcher.py tests/ai/mcp/test_mcp_dispatch_logging.py`

## 2. Verification

- [x] 2.1 Verify `fail-to-pass` and CI gates cleanly pass
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
