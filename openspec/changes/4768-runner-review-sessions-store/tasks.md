# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for runner session upload, `cache` bucket guard, local-first `findings` fallback, `--dry-run` request plan, MCP `review_findings` stored session read, and local-only `verify`
  - Verification: `$ uv run pytest tests/store/test_runner_session_store.py`
- [x] 1.2 Implement `cache` session target, recursive upload with retries and bucket guard, runner `_close_session` upload hook, and `devops review findings` store fallback + `--dry-run`
  - Verification: `$ uv run pytest tests/store/ tests/commands/test_review_dry_run.py tests/ai/review/test_review_runner_executor.py tests/ai/mcp/test_mcp_run_command.py`

## 2. Documents

- [x] 2.1 Update generated docs and MCP tool listing snapshot
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,constructs,test-tree`
