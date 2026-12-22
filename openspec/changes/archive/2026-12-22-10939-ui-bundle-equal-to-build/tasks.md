# Tasks

## 1. The check of the bundle (workflows)

Kind: other. Reads: `.github/workflows/design-tokens.yml`, `.github/workflows/ci.yml`, `web/vite.config.mjs`, `web/src/styles.css`, `docs/SDLC.md`.
Changes: `Makefile`, `.github/workflows/web-ui-bundle.yml`.

- [x] 1.1 Add the target `web-ui-check` and see it fail on the bundle of `origin/main`, with the changed file and the two build commands in its output.
  - Verification: `$ make -n web-ui-check`
- [x] 1.2 Add the workflow `web-ui-bundle.yml` with the path filter, the devtools image, `npm ci --ignore-scripts` and `make web-ui-check`.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
- [x] 1.3 Audit the workflow and run the workflow contract tests.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py`

## 2. The dead code and the equal bundle (deletion and data)

Kind: other. Reads: `web/src/main.ts`, `web/src/styles.css`, `src/devops_cli/roadmap/project_review/templates/review.html.j2`, `src/devops_cli/docs/`.
Changes: `web/src/main.ts`, `web/src/components/OpenUiExecutiveSlot.vue`, `web/src/styles.css`, `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js`, `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css`.

- [x] 2.1 Delete the block of `hydrateDocsPage` that reads `docs-page-data`, the block of `hydrateReviewPage` that mounts `devops-openui-slot`, the import of `OpenUiExecutiveSlot`, the 3 type fields that no code reads, and the component file.
  - Verification: `$ ! git grep -n -e docs-page-data -e devops-openui-slot -- web/src/main.ts`
- [x] 2.2 Delete the rules of `.docs-shell`, `.docs-grid`, `.docs-sidebar` and `.docs-prose`.
  - Verification: `$ ! git grep -n -e docs-shell -e docs-grid -e docs-sidebar -e docs-prose -- web/src/styles.css`
- [x] 2.3 Build the bundle with `npm ci --ignore-scripts` and `make web-ui`, and see `make web-ui-check` pass.
  - Verification: `$ make web-ui-check`
- [x] 2.4 Run the tests that read the bundle. Open one generated project review and one content-store index with the new bundle in Chromium, and see that each page hydrates with no console error.
  - Verification: `$ uv run pytest tests/design/test_web_theme.py tests/docs/test_vue_pages.py tests/docs/test_vue_site_layout.py tests/roadmap/project_review`

## 3. The documents (documents)

Kind: documents. Changes: `docs/SDLC.md`, `CONTRIBUTING.md`.

- [x] 3.1 Add the section of the job `UI Bundle` and its `npm ci` exception to `docs/SDLC.md`, and name the build step for a Renovate pull request in `CONTRIBUTING.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
