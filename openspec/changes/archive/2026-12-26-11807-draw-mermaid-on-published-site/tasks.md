# Tasks

## 1. The Vue site draws its diagrams

- [x] 1.1 Write the failing tests of the build, of the dry run and of the page in Google Chrome.
  - Verification: `$ uv run pytest -n 2 tests/docs/test_vue_pages.py tests/commands/test_docs_site.py`
- [x] 1.2 Install the library with the step of the Zensical stage, and load it on the pages with a diagram.
  - Verification: `$ uv run pytest -n 2 tests/docs/test_vue_pages.py tests/commands/test_docs_site.py`
- [x] 1.3 Draw the fences in `web/src/diagrams.ts` and build the bundle.
  - Verification: `$ make web-ui-check`
- [x] 1.4 Open the page in Google Chrome.
  - Verification: `$ uv run pytest -m browser -n 0 tests/docs/test_vue_site_layout.py`

## 2. The check of the published site

- [x] 2.1 Write the failing tests of the option `--vue`, and add it to `.github/scripts/docs_theme_check.py`.
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_theme_check.py`
- [x] 2.2 Build the Vue site in `docs-site.yml` and check it, and start `pages.yml` for a change below `web/docs-site/`.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`

## 3. The documents

- [x] 3.1 Correct `docs/SDLC.md` and `docs/DESIGN.md`, and give the first commit of the git graph a shorter label.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the next run of the workflow `Pages`, run `uv run python .github/scripts/docs_theme_check.py --vue <copy of the published site>` and give its exit code. The expected result is 0.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
