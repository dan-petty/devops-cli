# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/onboard/test_onboard_rows.py` and `tests/github/onboard/test_onboard_routes.py` covering `gh pr checks --watch`, non-required check failures, `pending` and `no checks reported` waiting states, timeout exit `124`, `SUCCESS`/`SKIPPED` propagation to Row 10, `gh pr merge --auto --squash --match-head-commit`, `--plan` `RUN gh pr merge <n>` recording, removal of legacy poll/GraphQL symbols, and updated `ROUTES`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest tests/github/onboard/test_onboard_rows.py tests/github/onboard/test_onboard_routes.py -q`
- [x] 1.2 Implement `gh pr checks` + `gh pr merge` in `src/devops_cli/github/onboard/template_pr.py`, replace `pull-auto-merge` with `pull-merge` and update `READS` in `src/devops_cli/github/onboard/routes.py`, and update `tests/support/github_repository.py`
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest tests/github/onboard/ -q`

## 2. Documents & Checks

- [x] 2.1 Verify OpenSpec checks and CI quality gates
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml devops ci --only lint,format,typecheck,security,docs,test-tree`
