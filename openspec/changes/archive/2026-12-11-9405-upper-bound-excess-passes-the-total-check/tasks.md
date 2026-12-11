# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the 2026-12-10 rows, a shortfall of 6 percent, an exact-price excess and a one-sided model
  - Verification: `$ uv run pytest tests/ai/spend/test_openrouter_reconcile.py`
- [x] 1.2 Query the gateway spend for each model and check each model against its billed `usage`
  - Verification: `$ uv run pytest tests/ai/spend/test_openrouter_reconcile.py`

## 2. Documents

- [x] 2.1 Change the requirements of the capability
  - Verification: `$ uv run devops openspec validate`
