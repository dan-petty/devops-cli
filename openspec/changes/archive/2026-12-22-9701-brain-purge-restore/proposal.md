# Proposal: #9701

## Why
After #9691, `valkey-roadmap` is the system of record for durable brain entries with no TTL. Operators need a way to purge one entry completely (including disk persistence) and to restore durable entries from a snapshot without overwriting live `purged` denies or touching coordination keys.

## What Changes
- Add `src/devops_cli/roadmap/brain_purge.py` implementing `purge_entry` and `restore_entries`.
- Add `devops roadmap brain purge` and `devops roadmap brain restore-entries` CLI subcommands with help text in `src/devops_cli/lang/en/help.py`.
- Add the `brain-purge` template to `k8s/devops/workflowtemplate-roadmap-brain.yaml` (keeping `entrypoint: brain-daily`).
- Document the restore runbook, retention after purge, and Agent Steps entries in `docs/CLUSTER.md` and `SECURITY.md`.
- Add unit tests in `tests/roadmap/test_brain_purge.py` and `tests/roadmap/test_brain_restore_entries.py`.

## Capabilities
- `project-brain/upkeep`: entry purge and loopback snapshot restore.

## Impact
- Unblocks #4693 and #7389.
- Keeps coordination keys untouched during restore.

## Feasibility
Confirmed against HEAD: `brain` ACL already grants `+info +bgsave +bgrewriteaof`, `brain_durable.py` reloads on `purged_at`, and `brain_store.py` already supports `purged` denies with no TTL and `write_entries`.

## Existing Tool Considered
Valkey `BGREWRITEAOF`, `BGSAVE SCHEDULE`, and `INFO persistence` (in-use), plus Argo Workflows mutex `brain` (in-use).
