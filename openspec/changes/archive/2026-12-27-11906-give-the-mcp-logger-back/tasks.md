# Tasks

## 1. Give the logger back

- [x] 1.1 Restore the handlers, the level and `propagate` of `devops_cli.ai.mcp.remote` after each test of `test_mcp_serve.py`.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/commands/test_mcp_serve.py tests/commands/test_brain_notes.py`
