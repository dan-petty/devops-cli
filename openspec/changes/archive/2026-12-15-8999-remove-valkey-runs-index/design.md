# Design

## Decisions
- Remove the shared Valkey run index (`RunIndex`, `RunIndexNotConfiguredError`, `share_runs`, `runs.index_url`, `runs.index_password`, `DEFAULT_RUNS_INDEX_TIMEOUT_SECONDS`, `CONST_RUNS_INDEX_*`, `valkey-runs-auth`, and `llm/valkey-runs.yaml`) because the local data directory is already the source of truth and live cluster measurement showed zero keys and zero active application clients.
- Keep `devops ai runs connect` as an explicit stop command that exits 1 and names the local run store so operators learn where runs live.
- Remove `devops ai runs reindex` and all Valkey `plan_ai_runs_*` builders, classifying the remaining local-only `devops ai runs` subcommands under `no-external-request` (with local `--dry-run` preview on `baseline set`).

## Rejected alternatives
- Keep `valkey-runs` and close its NodePort: rejected because the manifest lives in the homelab repository and the instance has zero keys and zero measured readers.
- Replace `valkey-runs` with another shared store: rejected because no workstation shares evaluation runs through a second store.
- Delete `devops ai runs connect` completely: rejected because the issue requires a clear exit-1 message naming the replacement.
