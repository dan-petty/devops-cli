# Tasks

## 1. The state "Not known"

- [x] 1.1 Add the state to `_STATES` of `tests/design/test_phosphor.py`, so that the parity test fails
  - Verification: `$ uv run pytest tests/design/test_phosphor.py`
- [x] 1.2 Add the variant to `phosphor.css` and `report.css`, and the shape to `report.html.j2` and `docs/DESIGN.md`
  - Verification: `$ uv run pytest tests/design/test_phosphor.py`

## 2. The rules

- [x] 2.1 Add the tests for the numbers of the rules and for the chroma of each ground
  - Verification: `$ uv run pytest tests/design/test_design_spec.py`
- [x] 2.2 Write the rule families D, F and P, and make C10, T6 and the rows Mermaid and Status mark agree with them
  - Verification: `$ uv run pytest tests/design`

## 3. Documents

- [x] 3.1 Write ADR 0083
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`
