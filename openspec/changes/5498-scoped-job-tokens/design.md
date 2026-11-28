# Design

## Decisions
- Place `ROW_TOKEN_PERMISSIONS`, `row_token_permissions`, and `mint_row_installation_token` in `src/devops_cli/github/app_installation.py` beside `GitHubApp` and `mint_installation_token` so all App token mint logic stays in one module.
- Require `row: ServiceRow` as a mandatory parameter on `mint_row_installation_token(row, ...)` and resolve `row_token_permissions(row)` before building or posting the access-token request.
- Raise `ConfigurationError` with the unknown row name (`ERRORS.git.github_app_row_permissions_missing`) when a caller passes an unlisted row.

## Rejected alternatives
- Adding a mandatory `row` parameter directly to `mint_installation_token`: breaks external-App callers (`devops gh app-token` Renovate App and `tf/access.py` reader App) that have no roadmap `ServiceRow`.
- Putting `ROW_TOKEN_PERMISSIONS` in `constants.py` or a new `roadmap/` module: separates the table from `mint_row_installation_token`.
