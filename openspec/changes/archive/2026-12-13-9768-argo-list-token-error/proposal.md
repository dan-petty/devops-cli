# Proposal: #9768

## Why

#9768: `devops argo cd applications list` exits 0 when Argo CD refuses the token. The command catches each error of the read and shows it as a row of the table, with the hint `Run: devops k8s sync-secrets`. The MCP server reports a tool error only when the command exits non-zero, so the tool `argo_cd_applications_list` reports success, and a chat model reads the error row as data. `argo cd applications get` already exits 1 on the same refusal.

The flag `--watch` of the list does not work at all. `LiveResourceWatcher` makes a Rich console without the theme of devops-cli, so the table, whose header style is the role `heading`, stops the watch with `MissingStyle` at the first view. `argo cd applications get --watch` and `argo rollouts status --watch` use the same watcher.

## What Changes

- The list reads Argo CD in `_read_argocd_apps`, which raises the error of a failed read. Without `--watch`, the wrapper of `new_typer()` prints the message of the `ArgoError` and the command exits 1 with no table.
- With `--watch`, a failed refresh shows the error as plain text in place of the table, and the watch goes on. The next refresh reads again.
- `LiveResourceWatcher` writes to the console of `get_console()`, which holds the role styles of `roles.ini`, when the caller gives no console.
- The help of the list states the exit status and the view of a failed refresh.
- The spec `argo-cd-apps-list` gets the two requirements.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-cd-apps-list`: adds the requirement "A failed read ends the list" and the requirement "A failed refresh of the watch shows the error".

## Impact

- `src/devops_cli/commands/argo.py`, `src/devops_cli/watchers/live_resource.py`, `tests/commands/test_argo.py`, `tests/watchers/test_watchers.py`, and the generated `docs/commands/argo.md` and `docs/MCP_TOOLS.md`.
- A script or an MCP client that runs the list gets exit status 1 and the error, not a table with an error row.
- A transport error, such as a refused connection, also ends the list with exit status 1. The CLI boundary reports it as `UNEXPECTED_ERROR`, as it does for `argo cd applications sync`.
- The message text of the refused token stays in `MESSAGES.argo.token_refused_no_password`. Open PR #9764 changes that line, and this change does not touch it.

## Feasibility

- The issue gives the probe of 2026-12-13 (v0.342.1): `argo_cd_applications_list` returned `is_error` false with the row `Error: Argo CD refused the stored token (argocd.token) with HTTP 401 ...`.
- `cd_apps_list` in `src/devops_cli/commands/argo.py` caught `Exception` and added the error as a row (`# noqa: BLE001`), and `argocd_api_request` raises `ArgoError` for the 401.
- On main (`c72e66be5`), `LiveResourceWatcher(lambda: format_argo_apps_table([...]).render()).watch(max_iterations=1)` raised `rich.errors.MissingStyle: Failed to get style 'heading'`.

## Existing Tool Considered

The CLI already has the error path: `_report_devops_error` of `new_typer()` prints a `DevOpsCLIError` and exits with its code, and Rich `Live` draws the watch. The change removes a catch and gives the watcher the themed console of `get_console()`. It builds no new tool: about 30 thousand tokens and 40 minutes.
