# Tasks

## 1. Behavior

- [x] 1.1 Delete `src/devops_cli/github/branch_protection.py`, `tests/github/test_github_branch_protection.py`, and classic branch-protection wiring in `gh.py`, `help.py`, and `constants.py`
  - Verification: `$ uv run devops gh --help`
- [x] 1.2 Rename dry-run test file to `tests/github/test_gh_api_status_secrets_dry_run.py` and update `tests/commands/test_cli_format_adoption.py`
  - Verification: `$ uv run pytest -n 0 tests/github/test_gh_api_status_secrets_dry_run.py tests/commands/test_cli_format_adoption.py`

## 2. Documents

- [x] 2.1 Update `command-dry-run-class` spec delta, append Status History line to ADR `0043`, regenerate CLI docs, and verify invariants
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run pytest -n 0 tests/invariants/test_adr_records.py`
