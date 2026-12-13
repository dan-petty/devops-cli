# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a 401 with no admin password makes the list exit 1 with the message and no table; a watch whose reads are refused, accepted and refused sends three reads and shows the error and no table; a watch view with the role `heading` renders.
  - Verification: `$ uv run pytest -q tests/commands/test_argo.py tests/watchers/test_watchers.py`
- [x] 1.2 Read Argo CD in `_read_argocd_apps` with no catch, show the error of a failed refresh in `_argocd_apps_view`, and give `LiveResourceWatcher` the console of `get_console()`.
  - Verification: `$ uv run pytest -q tests/commands/test_argo.py tests/commands/test_argo_apps_status.py tests/commands/test_argo_dry_run.py tests/watchers/test_watchers.py`

## 2. Documents

- [x] 2.1 State the exit status and the view of a failed refresh in the help of the list, and generate the command and MCP references again.
  - Verification: `$ uv run devops docs check`
