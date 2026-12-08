# Tasks

## 1. Behavior

- [x] 1.1 Write failing per-model reconcile test in `tests/ai/spend/test_openrouter_reconcile.py`
  - Verification: `$ uv run pytest -n 0 tests/ai/spend/test_openrouter_reconcile.py`
- [x] 1.2 Implement per-model summary, vendor-prefix price lookup, band check, and CLI text/JSON output
  - Verification: `$ uv run pytest -n 0 tests/ai/spend/test_openrouter_reconcile.py`

## 2. Documents

- [x] 2.1 Validate `make lint` and `diff-cover >= 90%`
  - Verification: `$ make lint`
