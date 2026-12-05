# Tasks

## 1. Behavior

- [x] 1.1 Add the failing test `tests/invariants/test_sys_path_guard.py`: a test that adds an entry or takes one off fails at its teardown, naming the entries, and a test that uses `monkeypatch.syspath_prepend` passes.
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_sys_path_guard.py`
- [x] 1.2 Add `tests/support/sys_path_guard.py`, and give `test_is_xdist_worker_detection` an object with no `workerinput` in place of a `pytest.Config`.
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_sys_path_guard.py tests/config/test_isolation_tripwire.py`
- [x] 1.3 Add the failing test `test_the_complexity_fact_keeps_sys_path_when_it_loads_lizard`, then keep `sys.path` across the lizard imports of `complexity_fact`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/project_review/test_review_facts.py`
- [x] 1.4 Run the full suite with the guard, so that no other test leaves `sys.path` changed.
  - Verification: `$ uv run pytest -q tests`

## 2. Documents

- [x] 2.1 Name the guard in the list of the floor in `docs/TESTING.md`.
  - Verification: `$ uv run devops docs check`
