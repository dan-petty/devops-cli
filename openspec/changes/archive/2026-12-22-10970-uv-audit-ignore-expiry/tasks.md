# Tasks

## 1. Behavior

- [x] 1.1 Parse `[tool.uv.audit]` comment expiry dates in `src/devops_cli/security/ignore_expiry.py`
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py -q`
- [x] 1.2 Add unit test for `ignore` and `ignore-until-fixed` expiry comments
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py -q`

## 2. Documents

- [x] 2.1 Update `SECURITY.md` Renewal paragraph
  - Verification: `$ uv run ruff check src/devops_cli/security/ignore_expiry.py tests/security/test_ignore_expiry.py`
