# Tasks

## 1. Fail-first tests

- [x] 1.1 Add failing tests for `REGISTRY` vs Click option parity, `gh run view`/`gh run download` registry contracts, `gh run list`/`view`/`download` CLI behavior, and `usage_hints.yaml` rows
  - Verification: `$ uv run pytest -n 0 -q tests/core/test_passthrough.py tests/commands/test_gh_cmd.py tests/core/test_usage_hints.py`

## 2. Implementation, MCP Schema, and Docs

- [x] 2.1 Implement `runs_list_cmd`, `runs_view_cmd`, `runs_download_cmd`, `run_view.py` helpers, `REGISTRY` entries, `_PATH_PARAM_RESTRICTIONS` bounds, `usage_hints.yaml` rows, regenerated docs, and updated MCP tool listing snapshot
  - Verification: `$ uv run devops docs generate && uv run pytest -n 0 -q tests/core/test_passthrough.py tests/commands/test_gh_cmd.py tests/core/test_usage_hints.py tests/github/test_gh_issues_milestones_labels_runs_dry_run.py tests/commands/test_cli_format_adoption.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_mcp_tool_listing.py tests/docs/test_docs.py`
