# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `derive_answers`, flag precedence in `render_answers`, and end-to-end onboard derivation
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_baseline.py`
- [x] 1.2 Implement `derive_answers`, `render_answers(..., derived=...)`, and row-2 answer reads in `baseline.py`, `run.py`, and `routes.py`
  - Verification: `$ uv run devops ci test tests/github/onboard/`

## 2. Documents

- [x] 2.1 Update `repos-onboard` OpenSpec requirements
  - Verification: `$ uv run devops openspec check`
