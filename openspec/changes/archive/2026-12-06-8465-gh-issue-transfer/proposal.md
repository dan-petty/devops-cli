# Proposal: #8465

## Why

`devops gh issue` lacks a `transfer` verb, leaving agents unable to move an issue across repositories without hand-crafting a `transferIssue` GraphQL mutation via `devops gh api graphql` (which requires looking up two node IDs). Meanwhile, `docs/ROADMAP_WORKFLOW.md` and `docs/roadmap/stage.md` already support transferred issues and AGENTS.md Rule 7 forbids running bare `gh`.

## What Changes

- Add `issue_transfer_args` and `plan_issue_transfer` in `src/devops_cli/github/issues.py`.
- Add `@issue_app.command("transfer")` with `number`, `destination_repo`, `-R/--repo`, and `--dry-run` in `src/devops_cli/commands/gh.py` (`max_retries=0`), plus help text in `src/devops_cli/lang/en/help.py`.
- Register `"gh issue transfer"` in `src/devops_cli/core/passthrough.py` (`mode="write"`, owned `-R/--repo`, MCP allowlist, and write refused options) and add `("issue", "transfer")` to `CONST_GH_GRAPHQL_PORCELAIN_COMMANDS` in `src/devops_cli/config/constants.py` so the rate limiter accounts it under `graphql`.
- Update `docs/ROADMAP_WORKFLOW.md` ("The issue of a record") and regenerate `docs/commands/gh.md` via `uv run devops docs generate`.
- Add unit, dry-run, passthrough, and GraphQL rate-limiter tests.

## Capabilities

- `gh-issues-close`
- `tool-passthrough-registry`

## Impact

- Agents and operators can transfer issues cleanly with `devops gh issue transfer <number> <destination-repo> [-R OWNER/REPO] [--dry-run]`, charged accurately to GraphQL quota and documented in `docs/commands/gh.md` and `docs/ROADMAP_WORKFLOW.md`.

## Feasibility

- Verified directly against existing `issue_reopen_args`, `plan_issue_reopen`, `issues_reopen_cmd`, `"gh issue reopen"` passthrough entry, and `CONST_GH_GRAPHQL_PORCELAIN_COMMANDS`.

## Existing Tool Considered

Wraps GitHub CLI (`https://github.com/cli/cli`, MIT) `gh issue transfer` directly through the repository's pass-through layer (`run_gh`). Avoids ad-hoc GraphQL node ID lookups (~0 extra dependencies; ~60 lines across command, helpers, constants, passthrough, and docs).
