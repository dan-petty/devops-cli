# invariant-test-execution Specification

## Purpose

Keep whole-`src/` AST checks out of the heaviest invariant files with single-walk telemetry table collection, and isolate inner `pytester` runs of `test_hermetic_floor.py` behind a floor-only conftest so those three files stay at or under `15 s`.

## Requirements

### Requirement: The floor's inner runs load a floor-only conftest
Each in-process `pytester` run of `tests/invariants/test_hermetic_floor.py` SHALL use `--confcutdir` and a floor-only conftest so pytest registers no `tests.support` module as a plugin.

#### Scenario: The plugin list of an inner run
- **WHEN** an inner floor run starts with `--trace-config`
- **THEN** its output names no module under `tests.support`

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
