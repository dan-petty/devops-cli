# Tasks

## 1. Behavior

- [x] 1.1 Write failing branch-hook test for Copilot branch refusal and delete `.github/workflows/copilot-setup-steps.yml`
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_branch_form.py`
- [x] 1.2 Remove the Copilot branch exception from `.pre-commit-config.yaml` and `CONTRIBUTING.md`
  - Verification: `$ uv run pytest -n 0 -q tests/git/test_branch_form.py`

## 2. Documents

- [x] 2.1 Add ADR 0010 Status History note and update OpenSpec capabilities (`branch-name-hook`, `ci-gate-rows`, `ci-openssf-scorecard`)
  - Verification: `$ make lint && uv run devops openspec validate --all --strict`
