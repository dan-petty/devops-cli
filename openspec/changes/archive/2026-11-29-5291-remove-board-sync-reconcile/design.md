# Design

## Decisions
- Remove `sync` and `reconcile` commands, board card-writer functions, and MCP exposure table rows together so CLI, FastMCP, docs, and tests stay consistent.
- Keep `src/devops_cli/github/project_read.py`, `.github/project-template.json`, `_resolve_project_number`, `read_board`, `read_field_options`, and `fetch_repository_*` intact so `project workflows list`, `project status`, `project audit`, `views`, and kept unit tests continue working unchanged.
- Remove only the `| **Workspace & Sync** | GitHub Projects & Issues Views Sync & Audit |` row from `docs/ROUTINE_TASKS.md`, preserving the remaining six unrelated `| **Workspace & Sync** |` rows.

## Rejected alternatives
- **Removing `.github/project-template.json` and `project_read.py`**: Rejected because `status`, `audit`, `views`, and unit tests still depend on them.
- **Deleting all rows starting with `| **Workspace & Sync**` in `docs/ROUTINE_TASKS.md`**: Rejected because DevContainer, Multi-Repo Sync, Pages, Triage, SSH, and Roadmap Implement rows also share that category column.
