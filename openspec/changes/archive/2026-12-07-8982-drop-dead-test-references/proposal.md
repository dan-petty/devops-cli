# Proposal: #8982

## Why

Past pull requests deleted test files (`tests/invariants/test_source_tree.py`, `tests/roadmap/stage/test_roadmap_stage_constants.py`, `tests/roadmap/stage/test_roadmap_stage_class_claim.py`, `tests/roadmap/stage/test_roadmap_stage_models.py`), individual tests, and the `test-tree` gate, leaving dead references in `[tool.mutmut].pytest_add_cli_args_test_selection` (`pyproject.toml`), `docs/TESTING.md`, and two OpenSpec living specs (`test-ratchets` and `invariant-test-execution`).

## What Changes

- Register `@pytest.mark.mutation_skip` in `pyproject.toml`, mark all 34 live mutmut-skipped tests/params directly, replace all 42 `--deselect=` entries (including the 8 dead ones) with `"-m", "not mutation_skip"`, and keep all 11 existing `--ignore=` entries.
- Remove the stale invariant file list and stage-gate sentence from `docs/TESTING.md`.
- Remove the retired `test-ratchets` spec (`openspec/specs/test-ratchets/`) and update `openspec/specs/invariant-test-execution/spec.md` to reference the three existing files and drop `test-tree`.

## Capabilities

### Modified Capabilities
- `invariant-test-execution`: Update requirements and scenarios from the four files (including deleted `test_source_tree.py`) to the three remaining files (`test_telemetry_instruments.py`, `test_hermetic_floor.py`, `test_architectural_invariants.py`).

### Removed Capabilities
- `test-ratchets`: Remove the retired `test_source_tree.py` ratchet requirement (`_INTERNAL_PATCH_CEILING`, `_PRIVATE_IMPORT_CEILING`) deleted in `#8127` and `#8041`.

## Impact

- `pyproject.toml`, 28 test modules holding the 34 `mutation_skip` marks, `docs/TESTING.md`, `openspec/specs/invariant-test-execution/spec.md`, and deletion of `openspec/specs/test-ratchets/`.

## Feasibility

Verified directly against `[tool.mutmut]` in `pyproject.toml`, `docs/TESTING.md:102`, `openspec/specs/test-ratchets/spec.md`, `openspec/specs/invariant-test-execution/spec.md`, and pytest collection output.

## Existing Tool Considered

Built-in pytest markers and `-m` filtering (`https://docs.pytest.org/en/stable/example/markers.html`), natively supported by mutmut `pytest_add_cli_args_test_selection`. Adds no dependencies or custom tests.
