## ADDED Requirements

### Requirement: Retrieval eval tests import SciPy lazily
`tests/ai/benchmark/test_retrieval_eval.py` SHALL import `scipy` inside test functions rather than at module level so repo-wide `ruff check` (`TID253`) passes.

#### Scenario: Ruff check passes on retrieval eval tests
- **WHEN** `uv run ruff check` runs on the repository
- **THEN** it exits 0 with no `banned-module-level-imports` error in `tests/ai/benchmark/test_retrieval_eval.py`
