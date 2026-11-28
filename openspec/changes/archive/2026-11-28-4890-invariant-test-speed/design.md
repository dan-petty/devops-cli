# Design: #4890 Speed up the 4 heaviest invariant test files

## Decisions

1. **Move whole-`src/` checks into `tests/gate/tree_checks/`**
   - Split the moved whole-tree `parsed_source_trees` checks by domain across `source_tree.py`, `telemetry_instruments.py`, and `architectural_invariants.py` under `tests/gate/tree_checks/`.
   - Keep pure single-tree and small `tmp_path` ban/contract unit tests in the pytest files importing the shared helper functions from `tests/gate/tree_checks/*` so no logic is duplicated.

2. **Single-walk telemetry table collection**
   - Add `TelemetryWalkTables` and `collect_telemetry_tables(trees)` in `tests/gate/tree_checks/telemetry_instruments.py`, calling `tree_guard(trees)` and walking `trees.items()` and each AST once to gather scraped gauges, non-`emit` metric writes, and `emit` resource-label violations.
   - Expose `"telemetry_tables"` in `tests/gate/tree.py` so the three `check_*` functions read the single collected result.

3. **Floor-only conftest in `tests/invariants/test_hermetic_floor.py`**
   - Build the inner `conftest.py` via `pytester.makeconftest(...)` importing only the floor hooks, autouse guards, and the 5 fixtures used by floor tests (`config`, `clock`, `keyring_store`, `model_fake`, `scanner_fake`), without `pytest_plugins = ("tests.support.bootstrap",)`.
   - Pass `--confcutdir=<pytester.path>` and drop `-p tests.conftest` so `--trace-config` reports zero `tests.support` plugins.
