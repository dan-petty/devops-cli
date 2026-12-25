# Proposal

## Why

Two commands said `Synced` when Argo CD accepted a sync request (#11386). Argo CD answers the request before the sync ends, so a sync that failed later still read as a finished one. `devops argo cd fleet sync` also used the clusters `dev,staging,prod` when a person named none, so a short command could sync production.

## What Changes

- `devops argo cd fleet sync` and `devops argo cd gitops sync` in the mode `api` give the status `Sync requested` when Argo CD accepts the request. The table, the JSON output and the `status` label of `devops_cli_argo_target_sync_duration_seconds` and `devops_cli_argo_gitops_sync_total` hold the same words.
- **Breaking**: the JSON key `total_synced` of the fleet sync is `total_requested`. A dry run requests nothing, so its count is 0.
- **Breaking**: `devops argo cd fleet sync` needs `--clusters`. With no cluster name, a run and a dry run exit with status 2 and name the option. The MCP tool `argo_cd_fleet_sync` needs `clusters` too.
- `sync_fleet` has no default clusters, and `sync_fleet` and `sync_single_target` have no `dry_run` argument: the command prints the plan before it calls them.
- The mode `webhook` keeps the status `Triggered`, and the status `Synced` that Argo CD gives for an Application stays.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-sync-rollouts-teardown`: two requirements are added, one for the status of an accepted sync request and one for the clusters of a fleet sync.

## Impact

- Code: `src/devops_cli/argo/fleet.py`, `src/devops_cli/argo/gitops.py`, `src/devops_cli/models/argo.py`, `src/devops_cli/commands/argo.py`, `src/devops_cli/output/formatters/tables.py`, `src/devops_cli/config/constants.py`.
- Documents: `docs/commands/argo.md` and `docs/MCP_TOOLS.md` are generated again.
- No dashboard and no alert rule reads the two metrics, so no query changes.

## Feasibility

**Premise verdict:** holds

- On `origin/main` at `e3fa57555`, the new tests of the commands fail: the output holds `Synced` and no `Sync requested`, and a run with no `--clusters` sends a request to `web-dev`, `web-staging` and `web-prod`.
- `git grep -n devops_cli_argo -- k8s docs` finds nothing.

## Existing Tool Considered

The `argocd` CLI separates the request from the wait (`argocd app sync --async` and `argocd app wait`). The commands of this project send the request through the REST API, and the issue decides to report the request and not to wait. No tool is needed to change a status word and an option. The change deletes the dry-run branch of `sync_single_target` and the default clusters of `sync_fleet`.
