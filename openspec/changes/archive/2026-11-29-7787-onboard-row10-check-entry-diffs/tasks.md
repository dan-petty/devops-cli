# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/github/onboard/test_onboard_rows.py` for differing `integration_id` and duplicate live entries in `required_status_checks`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py`
- [x] 1.2 Add `_rule_check_entries` and `_entry_diff_lines` to `src/devops_cli/github/onboard/settings_rows.py` and wire them in `_required_check_lines`
  - Verification: `$ uv run devops ci test tests/github/onboard/`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, linting, formatting, types, docs, and CI checks pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,typecheck,constructs,swallowed-failures,deps,docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
