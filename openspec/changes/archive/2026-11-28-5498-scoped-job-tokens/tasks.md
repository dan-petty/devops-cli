# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/test_job_token_permissions.py` for per-row table coverage, stage scoped token mint, unknown row error, and required `row` argument
  - Verification: `$ uv run pytest tests/github/test_job_token_permissions.py`
- [x] 1.2 Implement `ROW_TOKEN_PERMISSIONS`, `row_token_permissions`, and `mint_row_installation_token` in `src/devops_cli/github/app_installation.py`
  - Verification: `$ uv run pytest tests/github/test_job_token_permissions.py tests/github/test_github_app_identity.py tests/github/test_app_installation.py`

## 2. Documents

- [x] 2.1 Verify docs and static gates pass
  - Verification: `$ uv run devops ci --check --only docs,lint,format,typecheck`
