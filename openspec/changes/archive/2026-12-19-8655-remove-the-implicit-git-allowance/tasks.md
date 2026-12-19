# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests
  - Verification: `$ uv run pytest tests/invariants/test_suite_refuses_real_programs.py`
- [x] 1.2 Remove the git allowance, read the marks in a setup hook and mark the files that start git
  - Verification: `$ uv run pytest tests -n 8`

## 2. Documents

- [x] 2.1 Update docs/TESTING.md
  - Verification: `$ uv run devops docs check`
