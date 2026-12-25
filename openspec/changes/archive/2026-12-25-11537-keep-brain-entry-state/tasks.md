# Tasks

## 1. A restore keeps the record of the snapshot

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_purge.py`, `tests/roadmap/test_brain_restore_entries.py`.

- [x] 1.1 Write `test_a_restored_entry_is_the_record_of_the_snapshot` for the states `active`, `stale` and `retired`, on an empty store, on a store that holds the entry and on a store that holds a damaged entry. Write the tests for a field and a schema that this release does not name, for the lifecycle after a restore and for an entry that moved to another scope.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_restore_entries.py` (the tests fail before task 1.2)
- [x] 1.2 Give `write_entries` the argument `snapshot`, and give it the records of the snapshot in `_restore_scope_entries`. Delete the copy of the record fields and the parameter `now` of `restore_entries`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_restore_entries.py tests/roadmap/test_brain_store.py tests/roadmap/test_brain_purge.py tests/roadmap/test_brain_proposals.py`

## 2. The runbook tells what a restored entry is

Kind: documents. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Say in the step of `restore-entries` that an entry keeps its state and its dates.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: when a daily copy of the store holds a durable entry, do the restore test of `dan-petty/homelab#1402` again with the released image, and post in one comment on the item if each entry is equal to its record in the snapshot.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
