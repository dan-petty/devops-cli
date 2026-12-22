# Design

## Decisions
- `purge_entry` removes entry fields, pending copies, and matching `brain-jobdigest:*` lines, records a no-TTL `purged` deny, sets `brain-rev` `purged_at`, runs `BGREWRITEAOF` and waits until completion, runs `BGSAVE SCHEDULE` and waits for a newer `rdb_last_save_time`, and logs an ids-only tombstone line.
- `restore_entries` validates the snapshot host is strictly loopback (`127.0.0.1`, `::1`, `localhost`) before any connection, preserves live `purged` denies, removes stale live entry fields, writes restored entries through `brain_store.write_entries` (bumping `brain-rev` once per scope), and touches no coordination key.
- `workflowtemplate-roadmap-brain.yaml` keeps `brain-daily` as entrypoint and adds `brain-purge` with parameters `entry` and `reason`.

## Rejected alternatives
- Valkey `DUMP`/`RESTORE`/`MIGRATE`: dangerous commands that bypass deny rules and `write_entries`.
- Restoring coordination keys from an old snapshot: risks losing a halt or sentinel decision.
