# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a pending row records `verdict`, a not readable row records `error`
  - Verification: `$ uv run pytest tests/commands/test_repos_onboard.py -k records_the_status`
- [x] 1.2 Split drift from failure in `OnboardReport` and raise `VerdictExit` for drift in a plan
  - Verification: `$ uv run pytest tests/commands/test_repos_onboard.py`

## 2. Documents

- [x] 2.1 Spec delta of `repos-onboard` and the note in `docs/repos/onboard.md`
  - Verification: `$ uv run devops openspec validate 10632-onboard-drift-verdict`
