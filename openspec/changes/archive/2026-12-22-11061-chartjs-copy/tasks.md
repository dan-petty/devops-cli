# Tasks

## 1. The Chart.js copy in the bundle check (build)

Kind: other. Reads: `package.json`, `.github/workflows/pr-checks.yml`.
Changes: `Makefile`, `src/devops_cli/roadmap/project_review/assets.py`, `src/devops_cli/roadmap/project_review/assets/vendor/chart.js.version`, `.github/workflows/pr-checks.yml`, `tests/roadmap/project_review/test_review_presentation.py`.

- [x] 1.1 Set the pin to an older release in a scratch worktree and see `make web-ui-check` pass with the old copy.
  - Verification: `$ npm install --save-dev --save-exact --ignore-scripts chart.js@4.6.2 && make web-ui-check`
- [x] 1.2 Write the copy and its version in `make web-ui`, and compare the folder `assets/` in `make web-ui-check`.
  - Verification: `$ npm ci --ignore-scripts && make web-ui-check`
- [x] 1.3 Read `CHART_JS_VERSION` from the written file.
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_presentation.py`
- [x] 1.4 Name both causes in the annotation of the step.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`

## 2. The Renovate prefix (config)

Kind: other. Changes: `.github/renovate.json`, `tests/invariants/test_workflow_contracts.py`.

- [x] 2.1 Take `chart.js` out of `NOT_IN_BUNDLE`, see the contract test fail, and add the package to the rule.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`

## 3. The documents (documents)

Kind: documents. Changes: `docs/SDLC.md`, `CONTRIBUTING.md`.

- [x] 3.1 State the Chart.js copy, the folder to commit and the prefix.
  - Verification: `$ uv run devops docs check`
