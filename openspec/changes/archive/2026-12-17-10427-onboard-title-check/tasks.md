# Tasks

## 1. Behavior

- [x] 1.1 Write failing test
  - Verification: `$ uv run pytest tests/github/onboard/test_onboard_rows.py -k row_9_writes_no_required_check`
- [x] 1.2 Leave the check out of the settings file that row 9 adds
  - Verification: `$ uv run pytest tests/github/onboard`

## 2. Documents

- [x] 2.1 Update docs/repos/onboard.md
  - Verification: `$ uv run devops docs check`
