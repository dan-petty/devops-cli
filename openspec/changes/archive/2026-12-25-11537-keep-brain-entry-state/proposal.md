# Proposal: #11537

## Why

`devops roadmap brain restore-entries` gives each entry of the snapshot to the writer function as a new proposal (#11537). The writer function gives a proposal the state `active`, the review state `pending_review` and the time of the write. So a restore brings a stale or retired entry back into the digests, and the periods of 60 and 30 days of its lifecycle start again. A restore for damaged data does the same to the healthy entries of the live store.

## What Changes

- A restored entry is the record of the snapshot, field for field: its state, its review state, its dates, its variants, its topic, its origin class and each field that this release does not name.
- A field that only the live record holds goes, because that record can be the damaged one.
- The writer function stays the one writer of an entry. A restore gives it the records of the snapshot in an argument that the accept step never gives. So no proposal can set a lifecycle field, and the pending field of a restore holds ids only.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `project-brain/durable-entries`: a restore writes the record of the snapshot, and the callers of the writer function name the restore.

## Impact

- Source: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_purge.py`.
- Tests: `tests/roadmap/test_brain_restore_entries.py`.
- Documents: `docs/CLUSTER.md`, the restore of brain entries.
- The parameter `now` of `restore_entries` goes, because a restore writes no time.
- No setting, command, option, metric or manifest changes.

## Feasibility

**Premise verdict:** holds

The command ran on 2026-12-25 against a scratch Valkey 9.2.2 on loopback, with one entry in each of the states `active`, `stale` and `retired` in the snapshot:

- On an empty store, each entry lost `variants` and `topic`, got the origin class `curator`, and got the time of the restore as `valid_from` and `updated_at`. The stale and the retired entry also lost `invalid_at` and became `active`.
- On a store that held the same entries, the stale and the retired entry became `active`, and each entry got the origin class `curator` and a new `updated_at`.

## Existing Tool Considered

Valkey has `DUMP` and `RESTORE`, which copy a full key with no change. The design of #9701 rejects them: they are commands of the class `dangerous`, and they pass over the denies and the writer function. One key also holds all entries of a scope, so a purged entry comes back. The change gives the present writer function one argument: about 20k tokens and 1 hour. Internal code deleted: the copy of nine record fields in `_restore_scope_entries`.
