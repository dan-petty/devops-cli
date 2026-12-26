# Tasks

## 1. A restore keeps a field that is no entry

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_purge.py`, `tests/roadmap/test_brain_restore_entries.py`.

- [x] 1.1 Write `test_a_restore_keeps_the_canary_and_deletes_an_entry_that_the_snapshot_lacks`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_restore_entries.py` (the test fails before task 1.2)
- [x] 1.2 Leave out the live fields that start `_` in the list of the entries to delete.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_restore_entries.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
