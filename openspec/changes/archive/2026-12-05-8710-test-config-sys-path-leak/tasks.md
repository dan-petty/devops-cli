# Tasks

## 1. Behavior

- [x] 1.1 Add the failing test `test_the_complexity_fact_keeps_sys_path_when_it_loads_lizard`, then keep `sys.path` across the lizard imports of `complexity_fact`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/project_review/test_review_facts.py`
- [x] 1.2 Give `test_is_xdist_worker_detection` an object with no `workerinput` in place of a `pytest.Config`.
  - Verification: `$ uv run pytest -n 0 -q tests/config/test_isolation_tripwire.py`
