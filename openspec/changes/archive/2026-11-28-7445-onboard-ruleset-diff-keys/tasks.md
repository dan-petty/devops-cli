# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/onboard/test_onboard_rows.py` covering added rule types (`code_scanning`, `code_quality`), omitted matching checks, non-rule key diffs, and identical plan/apply lines.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_onboard_ruleset_merge.py`
- [x] 1.2 Implement per-key and per-rule change formatting via `_ruleset_change_lines` in `src/devops_cli/github/onboard/settings_rows.py`.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_onboard_ruleset_merge.py`

## 2. Documents

- [x] 2.1 Update the `repos-onboard` capability specification delta and verify OpenSpec checks pass.
  - Kind: other.
  - Verification: `$ uv run devops openspec check`

Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
