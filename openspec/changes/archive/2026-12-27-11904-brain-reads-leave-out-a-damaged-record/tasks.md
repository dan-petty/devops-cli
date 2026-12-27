# Tasks

## 1. The reads leave out a damaged pending record

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_store.py`. Changes: `src/devops_cli/roadmap/brain_pending.py`, `src/devops_cli/roadmap/brain_durable.py`, `tests/roadmap/test_brain_durable.py`, `tests/commands/test_brain_commands.py`.

- [x] 1.1 Add the tests: a good and a damaged record in one hash, read by search, show, the list of ids and the start digest; a field that holds no record; a field that `propose` does not write; a record of a newer schema; and a time that no output can encode, through the real app of the endpoint. Then read through `read_field`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_durable.py tests/commands/test_brain_endpoint_visibility.py`
- [x] 1.2 The commands read the records of `propose` as before.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_brain_commands.py tests/commands/test_brain_notes.py tests/roadmap/test_brain_records.py`

## 2. A value that is no record stops no purge and no tombstone

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_purge.py`, `src/devops_cli/roadmap/brain_store.py`, `tests/roadmap/test_brain_purge.py`, `tests/roadmap/test_brain_tombstones.py`.

- [x] 2.1 Add the tests: a purge with a list, a number, a text, `null`, 5,000 digits and 200,000 levels beside a second such value and a pending copy of the entry; a tombstone beside such values. Then pass over a value that is no JSON object.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_purge.py tests/roadmap/test_brain_tombstones.py`
