# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/test_item_grounding.py` for multi-item grounding, incomplete closing reads, missing archives/closed/foreign/non-item in multi-item PRs, extra third archives, `closes_at_least_one_issue`, and absence of `grounding_closes_several_issues`
  - Verification: `$ uv run pytest -n 0 -q tests/github/test_item_grounding.py`
- [x] 1.2 Implement multi-item grounding in `src/devops_cli/roadmap/grounding.py`, remove `grounding_closes_several_issues` from `src/devops_cli/lang/en/messages.py`, update `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/config/constants.py`, `tests/github/test_merge_readiness.py`, and MCP tool snapshot
  - Verification: `$ uv run pytest -n 0 -q tests/github/test_item_grounding.py tests/github/test_merge_readiness.py tests/ai/mcp/test_mcp_tool_listing.py tests/commands/test_pr.py`

## 2. Documents

- [x] 2.1 Add ADR `0058` (`status: proposed`, `decision-makers: [owner]`), update `AGENTS.md`, `src/devops_cli/templates/AGENTS.md.j2`, `CONTEXT.md`, `CONTRIBUTING.md`, regenerate docs with `uv run devops docs generate`, and verify all checks
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py tests/invariants/test_living_specs.py && uv run devops docs check && make lint`
