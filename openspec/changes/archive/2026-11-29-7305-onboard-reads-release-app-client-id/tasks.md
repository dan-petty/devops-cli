# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for reading client ID from `template_repository`, keeping the step when missing, private key step text, and printing once-only steps once with count under `--all`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/commands/test_repos_onboard.py`
- [x] 1.2 Implement fallback client ID lookup in `settings_rows.py`, `once_only` step consolidation in `model.py`/`run.py`/`commands/repos.py`, and update `READS` in `routes.py`
  - Verification: `$ uv run devops ci test tests/github/onboard/test_onboard_rows.py tests/commands/test_repos_onboard.py`

## 2. Documents

- [x] 2.1 Write OpenSpec delta spec for `repos-onboard`
  - Verification: `$ uv run devops openspec check`
