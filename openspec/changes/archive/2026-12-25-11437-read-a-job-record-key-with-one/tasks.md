# Tasks

## 1. A job record key is read with one lookup

Kind: behavior. Changes: `src/devops_cli/roadmap/stores/store.py`, `tests/roadmap/stores/test_roadmap_store_record_keys.py`.

- [x] 1.1 Write `test_a_read_of_a_full_record_calls_no_enum_that_does_not_hold_the_key`, which counts the calls of `Enum._missing_`. Write the guards for the member of each key, the JSON of a full record, a key that no enum holds and a key that two enums hold.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/stores/test_roadmap_store_record_keys.py` (the first test fails on the base, the guards pass)
- [x] 1.2 Give `JobRecord` the tagged union of `design.md`, and delete the second list of the enums.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores tests/server`
  - Verification: `$ uv run mypy src/devops_cli/roadmap src/devops_cli/server`
