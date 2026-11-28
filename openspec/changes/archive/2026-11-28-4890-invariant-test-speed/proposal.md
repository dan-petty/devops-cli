# Proposal: #4890

## Why
The four heaviest test files (`tests/invariants/test_source_tree.py`, `tests/telemetry/test_telemetry_instruments.py`, `tests/invariants/test_hermetic_floor.py`, and `tests/invariants/test_architectural_invariants.py`) take `39.72 s` on `origin/main` under `pytest -n 4 -p no:cov` (target: `<= 15 s` from `#4700`). Each of the 4 xdist workers parses all of `src/` (`~3.56 s` setup each), the telemetry checks walk those ASTs three separate times, and every in-process `pytester` run of the floor reloads all `tests.support` plugins via `tests.conftest`.

## What Changes
- Move all whole-`src/` AST checks taking `parsed_source_trees` out of the four pytest files into `tests/gate/tree_checks/` (`source_tree.py`, `telemetry_instruments.py`, `architectural_invariants.py`), where the `test-tree` CI row parses `src/` once in one process.
- Collect telemetry gauge, metric-write, and resource-label tables in a single walk (`collect_telemetry_tables`) registered as a shared `test-tree` fixture in `tests/gate/tree.py`.
- Give `pytester` runs in `tests/invariants/test_hermetic_floor.py` a floor-only `conftest.py` with `--confcutdir` instead of loading `tests.conftest` and registering every `tests.support` module.
- Update `test_tree_walking_tests_use_tree_guard` and add invariant tests proving the four files hold no `parsed_source_trees` fixture, `collect_telemetry_tables` walks a tree map once, and inner floor runs register no `tests.support` plugin under `--trace-config`.

## Capabilities

### New Capabilities
- `invariant-test-execution`: Run whole-`src/` tree checks once in `test-tree` with single-walk telemetry collection and isolate inner `pytester` floor runs with a floor-only conftest so the four heaviest test files run in `15 s` or less.

## Impact
- `tests/gate/tree.py`, `tests/gate/tree_checks/source_tree.py`, `tests/gate/tree_checks/telemetry_instruments.py`, `tests/gate/tree_checks/architectural_invariants.py`
- `tests/invariants/test_source_tree.py`, `tests/telemetry/test_telemetry_instruments.py`, `tests/invariants/test_hermetic_floor.py`, `tests/invariants/test_architectural_invariants.py`

## Feasibility
Measured baseline on `perf/4890-invariant-test-speed` (`origin/main`): `190 passed in 39.72s` with `uv run pytest -n 4 -p no:cov -q --durations=20 ...`. Verified `tests/gate/runner.py` discovers `check_*` functions in `tests/gate/tree_checks/*.py` and caches shared fixtures per run.

## Existing Tool Considered
Existing parse cache (`tests/support/trees.py`), `test-tree` CI gate runner (`tests/gate/tree.py`, `tests/gate/runner.py`), and pytest `--confcutdir`. No new dependency needed.
