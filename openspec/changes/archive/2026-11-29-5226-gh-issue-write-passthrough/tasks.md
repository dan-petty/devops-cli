# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `REGISTRY` issue write entries (`tests/core/test_passthrough.py`), `command_resolver` invalid choices (`tests/core/test_docs_command_resolver.py`), MCP narrowed write schemas (`tests/ai/mcp/test_mcp_tool_registry.py`), store `reopen` error text, and `gh issue create`/`edit`/`close`/`reopen` pass-through CLI behavior (`tests/commands/test_gh_cmd.py`, `tests/commands/test_gh_issues_close.py`)
  - Verification: `$ uv run pytest tests/core/test_passthrough.py tests/core/test_docs_command_resolver.py tests/commands/test_gh_issues_close.py -q`
- [x] 1.2 Add `REGISTRY` entries in `src/devops_cli/core/passthrough.py`, GraphQL porcelain tuples in `src/devops_cli/config/constants.py`, `INVALID_CHOICE` in `src/devops_cli/core/command_resolver.py`, pass-through helpers in `src/devops_cli/github/issues.py`, updated CLI handlers in `src/devops_cli/commands/gh.py`, `already_closed` reopen text in `src/devops_cli/roadmap/stores/store.py`, and MCP schema/confinement narrowing in `src/devops_cli/ai/mcp/generator.py` and `path_confinement.py`; remove dead REST edit helpers and update MCP snapshot
  - Verification: `$ uv run pytest tests/core/test_passthrough.py tests/core/test_docs_command_resolver.py tests/commands/test_gh_cmd.py tests/commands/test_gh_issues_close.py tests/ai/mcp/test_mcp_tool_registry.py tests/ai/mcp/test_path_confinement.py tests/github/test_gh_issues_milestones.py tests/github/test_gh_issues_milestones_labels_runs_dry_run.py -q`

## 2. Documents

- [x] 2.1 Update `docs/SDLC.md`, `docs/roadmap/intake.md`, `.agents/skills/devops-roadmap/SKILL.md` (with `.claude/` and `.kilocode/` copies), `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, and regenerate docs via `uv run devops docs generate`
  - Verification: `$ uv run devops docs check && uv run devops ci --check --only docs,openspec,lint,format,typecheck`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
