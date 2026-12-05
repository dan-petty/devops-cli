# Tasks

## 1. Behavior and Tests

- [x] 1.1 Check fake GitHub commit/PR endpoints in `tests/github/onboard/` and write failing tests in `tests/github/onboard/test_onboard_rows.py` for closing empty open template PRs, naming `#<number>` and `closed`, keeping non-empty PRs open, and clean second runs
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/github/onboard/test_onboard_rows.py -k "closes_empty or owned_file"`
- [x] 1.2 Add `template-pull-close` route in `src/devops_cli/github/onboard/routes.py` and implement empty template PR closing in `src/devops_cli/github/onboard/template_pr.py`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/github/onboard/`

## 2. Documents and Static Checks

- [x] 2.1 Update `docs/repos/onboard.md`, validate OpenSpec strict, run `ruff`, `mypy`, `devops docs check`, and archive OpenSpec change
  - Verification: `$ unset VIRTUAL_ENV && uv run openspec validate 7888-onboard-closes-empty-template-pr --strict && uv run devops docs check`
