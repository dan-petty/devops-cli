# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `devops gh issue` pass-through (`view`, `list`, `status`, `create --body-file`), `triage` label counts, `--dry-run` argv plans, and MCP restrictions
  - Verification: `$ uv run devops ci test tests/commands/test_gh_cmd.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_prompts_and_resources.py`
- [x] 1.2 Implement `gh issue` pass-through helpers and commands, move label counts to `devops gh issue triage`, update MCP restrictions/resource/registry, and update interim `usage_hints.yaml`
  - Verification: `$ uv run devops ci test tests/commands/test_gh_cmd.py tests/github/test_gh_issues_milestones_labels_runs_dry_run.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_prompts_and_resources.py tests/core/test_usage_hints.py`

## 2. Documents

- [x] 2.1 Regenerate CLI reference documentation, MCP tool listing snapshot, and update GitHub project management KB doc
  - Verification: `$ uv run devops docs generate --check && uv run devops ci --only mcp,docs`
