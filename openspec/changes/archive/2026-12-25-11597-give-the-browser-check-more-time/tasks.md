# Tasks

## 1. The time limit (configuration)

- [x] 1.1 Set `timeout-minutes: 4` for the job `browser` in `.github/workflows/ci.yml`.
  - Verification: `$ uv run pytest -n 0 --no-cov tests/invariants/test_workflow_contracts.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
