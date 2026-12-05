# Tasks

## 1. Behavior

- [x] 1.1 Write failing `pytester` tests in `tests/config/test_isolation_tripwire.py` covering modified snapshot with `--snapshot-update`, deleted unused snapshot with `--snapshot-update`, non-snapshot mutation with `--snapshot-update`, and snapshot mutation without `--snapshot-update`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/config/test_isolation_tripwire.py`
- [x] 1.2 Implement `update_snapshots` and `snapshot_dirname` handling in `tests/support/workspace_tripwire.py`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/config/test_isolation_tripwire.py`

## 2. Documents

- [x] 2.1 Run `ruff`, `mypy`, `devops docs check`, and archive OpenSpec change
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs check`
