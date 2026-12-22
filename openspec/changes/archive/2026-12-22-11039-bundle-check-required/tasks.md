# Tasks

## 1. The bundle step of the required check (workflows)

Kind: other. Reads: `.github/workflows/pr-checks.yml`, `.github/workflows/ci.yml`, `.github/workflows/web-ui-bundle.yml`, `Makefile`, `docs/SDLC.md`.
Changes: `.github/workflows/pr-checks.yml`, `.github/workflows/web-ui-bundle.yml`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 Add the contract tests of the bundle step to `tests/invariants/test_workflow_contracts.py` and see them fail.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py -k bundle`
- [x] 1.2 Add the step `Check the Packaged UI Bundle` as the last step of the job `semantic-title`, and delete `.github/workflows/web-ui-bundle.yml`.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py`
- [x] 1.3 Check the syntax of the workflow and audit it.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`

## 2. The documents (documents)

Kind: documents. Changes: `docs/SDLC.md`, `CONTRIBUTING.md`.

- [x] 2.1 State the way in `docs/SDLC.md`: "Where a check runs", the second install exception and "The UI bundle". Correct the step for a Renovate pull request in `CONTRIBUTING.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The job `Semantic PR title` keeps an install of the lock file packages for the bundle step when it moves into the devtools image: #9839.
