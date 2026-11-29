# Proposal: #5226

## Why

Following ADR 0037 (`#5223`), CLI commands that wrap `gh` mirror upstream command verbs and flags and pass arguments through. On `origin/main` (`b4186ad1c`), `gh issue view`, `list`, `status`, and partial `create` (`#4848`) already delegate to `gh`, but the issue write commands still diverge from `gh` and retain REST orchestration:
- `devops gh issue create` (`src/devops_cli/commands/gh.py:1245`) lacks `-a/--assignee` and `-p/--project`.
- `devops gh issue edit` (`gh.py:1390`) accepts non-gh `-s/--state` and `--clear-milestone`, lacks `--remove-milestone`, `--add-assignee`, `--remove-assignee`, and `-F/--body-file`, and executes REST milestone/label lookups plus `gh api PATCH` (`src/devops_cli/github/issues.py:547-599`).
- `devops gh issue close` (`gh.py:1517`) accepts `--reason not-planned` and `--comment-file` instead of `-r 'not planned'` and `-c <text>`, and routes through `roadmap_store.close()`.
- `devops gh issue reopen` does not exist; `already_closed()` (`src/devops_cli/roadmap/stores/store.py:118`) still advises `--state open`; repository docs/skills show removed close forms; `command_resolver.py` does not flag invalid option choices during `devops docs check`; `REGISTRY` (`src/devops_cli/core/passthrough.py`) lacks write entries; and MCP schemas expose `body_file`/`comment_file`.

## What Changes

- Register `gh issue create`, `gh issue edit`, `gh issue close`, and `gh issue reopen` as `mode="write"` entries in `src/devops_cli/core/passthrough.py` (`REGISTRY`), and add `("issue", "edit")`, `("issue", "close")`, and `("issue", "reopen")` to `CONST_GH_GRAPHQL_PORCELAIN_COMMANDS` in `src/devops_cli/config/constants.py`.
- Add `-a/--assignee` and `-p/--project` to `devops gh issue create`; delegate `devops gh issue edit` (adding `--remove-milestone`, `--add-assignee`, `--remove-assignee`, `-F/--body-file`; removing `-s/--state`, `--clear-milestone`), `devops gh issue close` (`-r/--reason` defaulting to `completed`, refusing duplicate forms and `--duplicate-of` with exit 2, taking `-c/--comment`), and new `devops gh issue reopen` (`-c/--comment`) to single `run_gh` pass-through calls in `src/devops_cli/github/issues.py` and `src/devops_cli/commands/gh.py`.
- Remove unused REST edit helpers (`issues_edit_args`, `issues_edit_requests`, and unused `resolve_updated_labels` if unreferenced elsewhere); preserve Service helpers still called (`resolve_milestone_number` inside `create_repository_issue`).
- Update `already_closed()` in `src/devops_cli/roadmap/stores/store.py` to name `devops gh issue reopen {number}`.
- Restrict MCP write allowlists for `gh_issue_create`, `gh_issue_edit`, and `gh_issue_close` in `src/devops_cli/ai/mcp/generator.py` (`body_file`, `project`, `recover`, `editor`, `web` omitted) and remove `gh_issue_close` / `gh_issue_create` from `PATH_CONFINEMENTS` in `src/devops_cli/ai/mcp/path_confinement.py`, updating the MCP tool listing snapshot.
- Extend `src/devops_cli/core/command_resolver.py` (`CommandReferenceDefect.INVALID_CHOICE`) so `devops docs check` flags invalid option choices (such as `--reason not-planned`) while skipping `ArgvPlaceholder` tokens.
- Update `docs/SDLC.md`, `docs/roadmap/intake.md`, `.agents/skills/devops-roadmap/SKILL.md` (plus `.claude/` and `.kilocode/` copies), `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, and regenerate CLI/MCP docs via `uv run devops docs generate`.
- Add/update tests in `tests/commands/test_gh_cmd.py`, `tests/commands/test_gh_issues_close.py`, `tests/core/test_passthrough.py`, `tests/core/test_docs_command_resolver.py`, `tests/ai/mcp/test_mcp_tool_registry.py`, and `tests/github/test_gh_issues_milestones*.py`.
- The change carries spec deltas under `gh-issues-close`, `tool-passthrough-registry`, and `docs-cli-reference`, and fits in one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `gh-issues-close`: Pass-through `gh issue close`, `reopen`, `edit`, and `create`, store message, GraphQL porcelain entries, and narrowed MCP write schemas.
- `tool-passthrough-registry`: Write entries for `gh issue create`, `edit`, `close`, and `reopen`.
- `docs-cli-reference`: Command resolver detects invalid option choices (`CommandReferenceDefect.INVALID_CHOICE`).

## Impact

- Code: `src/devops_cli/core/passthrough.py`, `src/devops_cli/core/command_resolver.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/github/issues.py`, `src/devops_cli/commands/gh.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/ai/mcp/generator.py`, `src/devops_cli/ai/mcp/path_confinement.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`
- Documents & Skills: `docs/SDLC.md`, `docs/roadmap/intake.md`, `docs/commands/gh.md`, `docs/MCP_TOOLS.md`, `.agents/skills/devops-roadmap/SKILL.md`, `.claude/skills/devops-roadmap/SKILL.md`, `.kilocode/skills/devops-roadmap/SKILL.md`
- Tests: `tests/commands/test_gh_cmd.py`, `tests/commands/test_gh_issues_close.py`, `tests/core/test_passthrough.py`, `tests/core/test_docs_command_resolver.py`, `tests/ai/mcp/test_mcp_tool_registry.py`, `tests/github/`

## Feasibility

- Upstream `gh` CLI (`gh issue create --help`, `edit --help`, `close --help`, `reopen --help`) verified locally: supports `-t/-b/-F/-a/-l/-m/-p`, `--remove-milestone`, `--add-label`, `--remove-label`, `--add-assignee`, `--remove-assignee`, `-r {completed|not planned|duplicate}`, `-c/--comment`, `--duplicate-of`, and `reopen -c/--comment`.
- Upstream `cli/cli` `pkg/cmd/issue/close/close.go` source checks `CLOSED` state early and prints `! Issue ... is already closed` to stderr cleanly with exit 0 without mutating, and refuses pull requests cleanly.
- `#4848` (`91b805bed`) is merged and closed; no blocking dependencies remain.

## Existing Tool Considered

GitHub CLI `cli/cli` (`gh`, MIT, in use per ADR 0037) provides `gh issue create`, `edit`, `close`, and `reopen` including milestone/label/assignee resolution and comment posting in one command. Only thin pass-through argument builders, duplicate refusal, MCP schema allowlists, and invalid-choice checking in `command_resolver` are written here.
