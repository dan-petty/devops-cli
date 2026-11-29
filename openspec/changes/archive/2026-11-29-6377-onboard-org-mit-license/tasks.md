# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/github/onboard/test_onboard_rows.py` for organization creation (`POST /orgs/{org}/repos`), `license_template: "mit"` on create, and omitting `license_template` from `PATCH /repos/{repo}`
  - Verification: `pytest tests/github/onboard/test_onboard_rows.py -k create`
- [x] 1.2 Add `create-org-repository` route in `src/devops_cli/github/onboard/routes.py`, update `create_row` in `src/devops_cli/github/onboard/settings_rows.py`, update `{org}` expansion in `src/devops_cli/github/onboard/run.py`, update `tests/support/github_repository.py`, and refine `_OTHER_OWNERS["OpenTofu"]` in `tests/github/onboard/test_onboard_routes.py`
  - Verification: `pytest tests/github/onboard/ tests/commands/test_repos_onboard.py`

## 2. Documents

- [x] 2.1 Update `HELP.repos.onboard_create` in `src/devops_cli/lang/en/help.py` and verify docs/CI gates
  - Verification: `uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,test-tree,startup-imports`
