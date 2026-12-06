# Tasks

## 1. Behavior

- [x] 1.1 Update existing `human` tests to use `person_caller` and add failing agent-caller / counting-rule tests in `tests/commands/test_review_adjudication.py`, `tests/commands/test_review.py`, and `tests/ai/test_review_verification.py`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_review_adjudication.py tests/commands/test_review.py tests/ai/test_review_verification.py`
- [x] 1.2 Use `is_agent_caller()` in `src/devops_cli/ai/review/adjudication.py` and update its docstrings
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_review_adjudication.py tests/commands/test_review.py tests/ai/test_review_verification.py`

## 2. Documents

- [x] 2.1 Amend ADR `0053` and update `docs/SELF_IMPROVEMENT.md` and `CONTEXT.md`
  - Verification: `$ uv run pytest -n 0 -q tests/invariants/test_adr_records.py tests/commands/test_review_adjudication.py tests/commands/test_review.py tests/ai/test_review_verification.py && uv run devops docs check && make lint`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
