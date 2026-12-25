# Design

## Decisions

### One status word for an accepted request

`CONST_ARGO_SYNC_STATUS_REQUESTED` (`src/devops_cli/config/constants.py`) holds `Sync requested`. The packages `argo` and `output` read it, so the count, the metric label and the style of the table cannot take different words.

### The fleet sync names its clusters

`--clusters` has no default, so the command line parser refuses a run without it (exit status 2) before the dry-run branch and before any request. An empty list, such as `--clusters ""` or `--clusters ,`, gets the same exit status and names the option, because it names no cluster.

### The spec `command-telemetry` stays

The issue names that spec. Its scenario on the fleet sync gives the parent of the target span and no status word, and no requirement names the two metrics. The requirement on the label goes to `argo-sync-rollouts-teardown`, beside the status.

## Rejected alternatives

- **Wait for the end of the sync.** The issue rejects it: it needs a poll loop, a timeout and a new failure path.
- **Rename the status `Triggered` of the mode `webhook`.** The issue names only the mode `api`. A webhook tells Argo CD that a commit exists, and Argo CD decides whether it syncs, so `Sync requested` would claim too much there.
- **Keep the `dry_run` argument of `sync_fleet` and correct its status.** Its only caller, `fleet_sync`, returns the plan before the call, so the branch ran only in a test, and it recorded a metric for a sync that nobody requested.
