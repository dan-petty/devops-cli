# Tasks

## 1. Behavior

- [x] 1.1 Write failing TDD tests verifying the four files hold no `parsed_source_trees` fixture, `collect_telemetry_tables` performs one walk, and inner floor runs load no `tests.support` plugin under `--trace-config`
  - Verification: `$ uv run devops ci test tests/invariants/test_source_tree.py tests/telemetry/test_telemetry_instruments.py tests/invariants/test_hermetic_floor.py`
- [x] 1.2 Move whole-`src/` and whole-`tests/` AST checks into `tests/gate/tree_checks/` (`source_tree.py`, `telemetry_instruments.py`, `architectural_invariants.py`), wire single-walk `telemetry_tables` into `tests/gate/tree.py`, and switch `tests/invariants/test_hermetic_floor.py` inner runs to a floor-only conftest
  - Verification: `$ uv run devops ci --check --only test-tree && uv run pytest -n 4 -p no:cov -q --durations=0 tests/invariants/test_source_tree.py tests/telemetry/test_telemetry_instruments.py tests/invariants/test_hermetic_floor.py tests/invariants/test_architectural_invariants.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec artifacts and run quality gates
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,openspec,test-tree`
