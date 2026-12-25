# Tasks

## 1. The status of an accepted request

Kind: behavior.

- [x] 1.1 Write failing tests for the status in the table, the JSON output and the metric label of both commands, and for a refused request.
  - Verification: `$ uv run pytest -n 4 tests/argo/test_argo_fleet.py tests/argo/test_argo_gitops.py`
- [x] 1.2 Use `CONST_ARGO_SYNC_STATUS_REQUESTED` in the fleet sync, the GitOps sync and the two tables, and rename `total_synced` to `total_requested`.
  - Verification: `$ uv run pytest -n 4 tests/argo tests/output && ! git grep -n -E 'total_synced|"Synced"' -- src/devops_cli/argo src/devops_cli/models/argo.py src/devops_cli/output/formatters/tables.py`

## 2. The clusters of a fleet sync

Kind: behavior.

- [x] 2.1 Write a failing test for a run and a dry run that name no cluster.
  - Verification: `$ uv run pytest -n 4 tests/argo/test_argo_fleet.py`
- [x] 2.2 Remove the default of `--clusters` and of `sync_fleet`, and refuse an empty list.
  - Verification: `$ uv run pytest -n 4 tests/argo/test_argo_fleet.py tests/commands/test_argo_dry_run.py tests/ai/mcp`

## 3. Documents

Kind: documents.

- [x] 3.1 Generate the command and MCP documents again.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
