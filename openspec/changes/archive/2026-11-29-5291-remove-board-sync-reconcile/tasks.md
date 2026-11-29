# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for removal of `sync` and `reconcile` writers, CLI subcommands, and help entries.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/github/test_github_projects.py::test_board_writers_removed tests/commands/test_gh_cmd.py::test_gh_project_has_no_sync_or_reconcile tests/commands/test_gh_cmd.py::test_help_has_no_board_sync_or_reconcile -q`
- [x] 1.2 Remove `devops gh project sync` and `reconcile` commands, writer helpers, MCP entries, help/message strings, and obsolete test cases/fakes.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/github/test_github_projects.py tests/github/test_github_project_read.py tests/github/test_gh_project_views_pages_dry_run.py tests/commands/test_gh_cmd.py tests/ai/mcp/ tests/roadmap/stage/test_stage_run_allowlist.py -q`

## 2. Documents

- [x] 2.1 Remove the obsolete routine-task row and doc references, regenerate `docs/CLI_REFERENCE.md` and `docs/MCP_TOOLS.md`, and run CI static gates.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops docs generate && env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,security,docs,test-tree`
