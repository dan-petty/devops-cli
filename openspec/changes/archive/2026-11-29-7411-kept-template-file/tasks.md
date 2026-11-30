# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for writing rendered text over kept files, opening a template PR on differing files alone, and clean `copier update` merges.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/github/onboard/ tests/github/test_onboard_copier_update.py -q`
- [x] 1.2 Update `_template_changes` and `template_row` in `src/devops_cli/github/onboard/template_pr.py` and existing onboard row/service tests.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/github/onboard/ tests/github/test_onboard_copier_update.py -q`

## 2. Documents

- [x] 2.1 Update `docs/repos/onboard.md`, delta spec in `specs/repos-onboard/spec.md`, and verify static/doc checks.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,test-tree`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
