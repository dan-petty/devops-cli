# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for new `pr`/`gh` list, diff, checks, create, issue list options, usage hints, MCP limits, and `OWNER/REPO` / `gh api` host checks
  - Verification: `$ uv run pytest tests/core/test_passthrough.py tests/commands/test_pr_cmd.py tests/commands/test_gh_cmd.py tests/ai/mcp/test_mcp_argument_refusal.py`
- [x] 1.2 Add passthrough registry entries, `OWNER/REPO` callback, and `gh api` host validation in `src/devops_cli/core/passthrough.py` and command modules
  - Verification: `$ uv run pytest tests/core/test_passthrough.py tests/commands/test_gh_cmd.py tests/commands/test_pr_cmd.py tests/commands/test_pr_dry_run.py`
- [x] 1.3 Wire usage hints in `src/devops_cli/core/usage_hints.yaml` / `usage_hints.py` and MCP restrictions plus repo check in `src/devops_cli/ai/mcp/generator.py`
  - Verification: `$ uv run pytest tests/core/test_usage_hints.py tests/ai/mcp/test_mcp_argument_refusal.py tests/ai/mcp/test_mcp_tool_registry.py`

## 2. Documents

- [x] 2.1 Regenerate CLI and MCP docs plus MCP tool listing snapshot, and run `openspec validate --all --strict` and `devops docs check`
  - Verification: `$ uv run devops docs check && npm exec --offline -- openspec validate --all --strict`
