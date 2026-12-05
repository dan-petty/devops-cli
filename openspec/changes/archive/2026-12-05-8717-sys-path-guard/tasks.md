# Tasks

## 1. Fail a test that leaves sys.path changed (behavior)

Reads: `tests/conftest.py`, `tests/support/bootstrap.py`. Changes: `tests/support/sys_path_guard.py`, `tests/invariants/test_hermetic_floor.py`.

- [x] 1.1 Write the failing test: a `pytester` session with the guard runs tests that add an entry, add an entry again, take an entry off and move an entry, a test that leaks behind a fixture teardown that fails, a test and an autouse fixture that change the path through `monkeypatch`, and a last test that asserts that the path of the run is back.
  - Verification: `uv run pytest -q -p no:randomly tests/invariants/test_hermetic_floor.py -k sys_path`
- [x] 1.2 Add `tests/support/sys_path_guard.py` with the setup and teardown wrappers.
  - Verification: `uv run pytest -q -p no:randomly tests/invariants/test_hermetic_floor.py -k sys_path`
- [x] 1.3 Run the full suite with the guard, and confirm that it reports no test.
  - Verification: `uv run pytest -q tests`

## 2. Documents (documents)

Changes: `docs/TESTING.md`.

- [x] 2.1 Name the guard in the hermetic floor list and in the "Exists today" list.
  - Verification: `git grep -n -F 'the sys.path guard' docs/TESTING.md`
