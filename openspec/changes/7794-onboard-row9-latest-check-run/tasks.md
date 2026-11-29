# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/github/onboard/test_onboard_rows.py` for newer passing and newer failing check runs replacing older runs on Row 9
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py -k row_9`
- [x] 1.2 Filter check runs through `latest_run_of_each_check` in `_read_checks` (`src/devops_cli/github/onboard/template_pr.py`)
  - Verification: `$ uv run devops ci test tests/github/onboard/`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, linting, formatting, types, docs, and CI checks pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,typecheck,constructs,swallowed-failures,deps,docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
