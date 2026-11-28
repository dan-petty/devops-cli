# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `devops pr comment`, `devops gh pr comment`, `devops gh issue comment`, flags, exit-2 validation, `described=True` dry run, `max_retries=0`, stdout URL, `secondary rate limit`, MCP role/schema gating (`HALLUCINATED_PARAM` on `body_file`), and updated usage hints
  - Verification: `$ uv run pytest -n 0 tests/commands/test_pr_issue_comment.py tests/core/test_usage_hints.py`
- [x] 1.2 Add `pr comment` (`commands/pr.py`), `gh issue comment` (`commands/gh.py`), argument/plan helpers (`github/pr_plans.py`), `@dry_run_class("request-plan")`, `CONST_MCP_EXPOSURE_TABLE`, `_PATH_PARAM_RESTRICTIONS`, retire interim `comment` rows in `usage_hints.yaml`, and update `ROW_COUNT` in `tests/roadmap/stage/test_stage_run_allowlist.py`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_pr_issue_comment.py tests/core/test_usage_hints.py tests/invariants/test_dry_run_class_ratchet.py tests/ai/mcp/test_mcp_exposure_table.py tests/roadmap/stage/test_stage_run_allowlist.py`

## 2. Documents

- [x] 2.1 Add help/message strings, update MCP tool listing snapshot, regenerate CLI/MCP reference documentation, and pass static CI gates
  - Verification: `$ uv run devops docs generate && uv run devops docs generate --check && uv run devops ci --check --only format,lint,typecheck,docs,openspec,test-tree,startup-imports,security,swallowed-failures,constructs,domain,deps`
