# Tasks

## 1. Index older ADRs and confirm against all records in force

Kind: behavior.

- [x] 1.1 Write failing unit tests for indexed `fit_to_budget`, `AlternativesTools.read_adr`, indexed confirmation, `adr_hash_of`, and newest-ADR headroom in `tests/roadmap/test_roadmap_adr.py` and `tests/roadmap/test_roadmap_alternatives.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py`
- [x] 1.2 Return `AdrBudget(full, indexed)` from `fit_to_budget`, add `AlternativesTools.read_adr`, confirm and hash over all in-force ADRs, and update `src/devops_cli/ai/tasks/roadmap_alternatives.md` and `src/devops_cli/config/constants.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_limit_classes.py`
