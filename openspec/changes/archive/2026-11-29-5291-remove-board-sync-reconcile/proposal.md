# Proposal: #5291

## Why
ADR 0042 holds roadmap state in issues, labels, and body records, and built-in GitHub Projects workflows keep board cards updated. Keeping `devops gh project sync` and `devops gh project reconcile` adds dead command surface, help strings, MCP tools, and docs.

## What Changes
- Remove `devops gh project sync` and `devops gh project reconcile` from `src/devops_cli/commands/gh.py`.
- Remove `sync_remote_project`, `project_sync_requests`, `reconcile_project_custom_fields`, `reconcile_dry_run`, and board card-writer helpers from `src/devops_cli/github/projects.py` while keeping `src/devops_cli/github/project_read.py` and `.github/project-template.json` for `audit`, `status`, and `views`.
- Remove obsolete strings in `src/devops_cli/lang/en/help.py` and `src/devops_cli/lang/en/messages.py`, remove MCP exposure table entries and path confinements, and remove the `GitHub Projects & Issues Views Sync & Audit` row in `docs/ROUTINE_TASKS.md` (preserving all other `Workspace & Sync` rows).
- Update `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/github_project_management.md`, and regenerate `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/gh.md` plus the MCP tool snapshot.
- Delete `tests/github/test_github_projects_reconcile.py` and `tests/support/project_reconcile_fake.py`, remove sync/reconcile test cases, and add removal invariant tests in `tests/github/test_github_projects.py` and `tests/commands/test_gh_cmd.py`.

## Capabilities
- Cleanly removes board writer commands (`project sync`, `project reconcile`) without affecting `audit`, `status`, `link`, `list`, `template`, `workflows`, or `views`.

## Impact
CLI (`gh project`), `devops_cli.github.projects`, MCP tool surface, English help/messages catalogs, docs (`ROUTINE_TASKS.md`, `CLI_REFERENCE.md`, `MCP_TOOLS.md`, `SDLC.md`), KB task doc, and tests.

## Feasibility
Verified callers of `project_read.py`, `find_project_by_template`, `_resolve_project_number`, `ProjectMessages`, and `.github/project-template.json` in `src/` and `tests/`.

## Existing Tool Considered
Built-in GitHub Projects workflows keep board cards updated with zero repository code.
