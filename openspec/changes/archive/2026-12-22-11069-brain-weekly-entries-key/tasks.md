# Tasks

## 1. Behavior

- [x] 1.1 Add failing key format assertion in `tests/roadmap/test_brain_weekly.py`
  - Verification: `pytest -n 0 tests/roadmap/test_brain_weekly.py -q` failed with `valkey:roadmap:v1brain-entries:...` before fix
- [x] 1.2 Delegate `brain_weekly.entries_key` to `brain_store.entries_key`
  - Verification: `pytest -n 0 tests/roadmap/test_brain_weekly.py -q`

## 2. Checks

- [x] 2.1 Run `ruff`, `mypy`, and archive OpenSpec change
  - Verification: `ruff check`, `mypy`, and `devops openspec archive 11069-brain-weekly-entries-key --yes` pass
