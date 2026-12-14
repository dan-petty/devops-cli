# Proposal: Remove the project template and audit and views commands (#7803)

## Why
Owner decision 5 of 2026-11-12 removes `.github/project-template.json`. Eight CLI commands, five MCP exposure rows, and two MCP resources still load that file or call the removed commands.

## What Changes
- Remove `.github/project-template.json`, `CONST_PROJECT_TEMPLATE_PATH`, `load_project_template`, `project_template_path`, `ProjectTemplate`, `ProjectView`, and the template-only helpers in `src/devops_cli/github/projects.py`.
- Remove `devops gh project status`, `devops gh project audit`, `devops gh project template`, and the `devops gh views` command group (`list`, `spec`, `sync`, `audit`) from `src/devops_cli/commands/gh.py` and `src/devops_cli/lang/en/help.py`.
- Require `--project-number` in `devops gh project workflows list`.
- Remove the five MCP exposure rows (`gh_project_audit`, `gh_project_status`, `gh_views_audit`, `gh_views_spec`, `gh_views_sync`), their path confinement entries, and the two MCP resources (`resource://gh/project/status`, `resource://gh/views/status`).
- Update `docs/ROUTINE_TASKS.md`, `docs/SDLC.md`, `src/devops_cli/ai/knowledge_base/devops_cli/tasks/github_project_management.md`, MCP snapshot, and generated docs.

## Impact
- `.github/project-template.json`, `src/devops_cli/github/projects.py`, `src/devops_cli/commands/gh.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/ai/mcp/path_confinement.py`, `src/devops_cli/ai/mcp/server.py`, docs, and tests.
