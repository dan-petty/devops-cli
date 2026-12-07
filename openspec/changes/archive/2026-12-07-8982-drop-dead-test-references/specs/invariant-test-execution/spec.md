## REMOVED Requirements

### Requirement: The four files hold no whole-tree check
**Reason**: `tests/invariants/test_source_tree.py` was removed in `#8127`.
**Migration**: Replaced by `The three files hold no whole-tree check`.

### Requirement: The four files run in 15 s or less
**Reason**: `tests/invariants/test_source_tree.py` was removed in `#8127`.
**Migration**: Replaced by `The three files run in 15 s or less`.

## ADDED Requirements

### Requirement: The three files hold no whole-tree check
`tests/telemetry/test_telemetry_instruments.py`, `tests/invariants/test_hermetic_floor.py`, and `tests/invariants/test_architectural_invariants.py` SHALL hold no test function that requests the `parsed_source_trees` fixture.

#### Scenario: Fixture scan of the three files
- **WHEN** an AST scan collects the parameter names of every `test_*` function in those three files
- **THEN** `parsed_source_trees` does not appear

### Requirement: The three files run in 15 s or less
Running `uv run pytest -n 4 -p no:cov -q --durations=0` on `tests/telemetry/test_telemetry_instruments.py`, `tests/invariants/test_hermetic_floor.py`, and `tests/invariants/test_architectural_invariants.py` on a quiet host SHALL pass in `15 s` or less.

#### Scenario: The three files on a quiet host
- **WHEN** pytest runs those three files with `-n 4 -p no:cov`
- **THEN** pytest reports `passed in` of `15 s` or less
