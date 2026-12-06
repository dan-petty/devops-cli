# Tasks

## 1. Implementation and Tests

- [x] 1.1 Add failing parametrized cases for ADR 0041 `Mastercard/restapi` and synthetic deferred vs rejected options in `tests/roadmap/test_roadmap_adr.py`
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_roadmap_adr.py`
- [x] 1.2 Add `_DEFERRED_OPTION` and `_says_deferred` and filter deferred options in `rejects()` (`src/devops_cli/roadmap/adr.py`)
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_roadmap_adr.py tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py`

## 2. Documents and Lint

- [x] 2.1 Update `openspec/specs/roadmap-alternatives/verdicts/spec.md` and run `make lint`
  - Verification: `make lint`
