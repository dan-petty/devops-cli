# Tasks

## 1. The site serves Mermaid itself

- [x] 1.1 Write the failing tests of the stage, of the guard of the site check and of the dry run.
  - Verification: `$ uv run pytest -n 2 tests/docs/test_site.py tests/docs/test_docs_theme_check.py tests/commands/test_docs_site.py`
- [x] 1.2 Add the pins of `web/docs-site/`, the install in the stage and the script of `overrides/main.html`.
  - Verification: `$ uv run devops docs site build --strict`
- [x] 1.3 Refuse other hosts in `.github/scripts/docs_theme_check.py`.
  - Verification: `$ uv run python .github/scripts/docs_theme_check.py .data/site-src/site`

- [x] 1.4 Keep Renovate below Mermaid 13 in `.github/renovate.json`.
  - Verification: `$ uv run pre-commit run renovate-config-validator --files .github/renovate.json`

## 2. The audit and the documents

- [x] 2.1 Read `web/docs-site/package-lock.json` in the hook `osv-scanner`, and start `docs-site.yml` for a change below `web/docs-site/`.
  - Verification: `$ uv run pre-commit run osv-scanner --hook-stage manual --all-files`
- [x] 2.2 Correct `docs/SDLC.md`, `docs/DESIGN.md`, `docs/ROUTINE_TASKS.md` and `CONTRIBUTING.md`, and generate the command reference.
  - Verification: `$ uv run devops docs check`
