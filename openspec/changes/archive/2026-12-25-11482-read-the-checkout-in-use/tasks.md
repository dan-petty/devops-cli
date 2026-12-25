# Tasks

## 1. Root of the checkout

- [x] 1.1 Add the tests of the 4 callers, with the folders of `tests/support/workspace_clone.py`. They fail on the base.
  - Verification: `$ uv run pytest -n 4 -q tests/ai/mcp/test_mcp_tool_argv.py tests/ai/test_repomap.py tests/ai/test_ai_diagram.py tests/ai/ast/test_treesitter_engine.py`
- [x] 1.2 Use `find_repo_root` in the code maps and in the path check of the MCP server.
  - Verification: `$ uv run pytest -n 4 -q tests/ai/mcp/test_mcp_tool_argv.py tests/ai/test_repomap.py tests/ai/test_ai_diagram.py tests/ai/ast/test_treesitter_engine.py tests/commands/test_ai_local_dry_run.py`
- [x] 1.3 Add the test of a project with no `.git` below a folder that is a Git repository. It passes on the base and fails with the root of `find_gate_root`.
  - Verification: `$ uv run pytest -n 4 -q tests/ai/mcp/test_mcp_tool_argv.py -k around_it`
