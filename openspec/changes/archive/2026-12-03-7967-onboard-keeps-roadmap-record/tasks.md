# Tasks

## 1. Behavior

- [x] 1.1 In `tests/github/onboard/test_service_onboard.py`, add a test that an unchanged round sends no write when the issue holds the record, and when it holds the section of refine and the record. Add a test that a changed round writes the new text and keeps the section and the record
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_service_onboard.py` fails before the fix
- [x] 1.2 In `_sync_onboarding_issue` of `src/devops_cli/github/onboard/service_onboard.py`, compare and replace only the text of the job, and keep the job blocks and the record
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_service_onboard.py` passes

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
