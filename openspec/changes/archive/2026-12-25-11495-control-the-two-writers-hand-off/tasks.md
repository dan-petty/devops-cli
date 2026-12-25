# Tasks

## 1. Control the hand-off

Kind: other.

- [x] 1.1 Poll the record lock through the `clock` fixture in `test_two_writers_take_turns_and_keep_both_marks`, and end the first writer at the first wait of the second writer
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_record_lock.py`
