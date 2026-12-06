# Tasks

## 1. Behavior

- [x] 1.1 Pin `@conventional-commits/parser` `0.4.1` in `package.json` and `package-lock.json`
  - Verification: `node -e "console.log(require.resolve('@conventional-commits/parser'))"`
- [x] 1.2 Add `.github/scripts/check-squash-message.test.mjs` and `.github/scripts/check-squash-message.mjs`
  - Verification: `node --test .github/scripts/check-squash-message.test.mjs`
- [x] 1.3 Wire Node setup, tests, and squash check into `.github/workflows/pr-checks.yml`
  - Verification: `uv run pre-commit run actionlint --hook-stage manual --all-files`

## 2. Verification

- [x] 2.1 Run `make lint`, `osv-scanner`, `zizmor`, and workflow contract tests
  - Verification: `make lint && uv run pytest -n 0 -q tests/invariants/test_workflow_contracts.py`
