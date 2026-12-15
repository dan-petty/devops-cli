# Tasks

## 1. Vue, Hummingbird, and OpenUI docs site frontend (behavior)

- [x] 1.1 Add `DocsSiteSearch.vue`, `data-ui-mode="docs"` hydration in `web/src/main.ts`, and `.docs-prose` typography in `web/src/styles.css`, and rebuild `make web-ui`.
  Verification: `$ make web-ui && ls -lh src/devops_cli/roadmap/project_review/assets/ui/`

## 2. Vue docs site builder and CLI integration (behavior)

- [x] 2.1 Write failing unit tests in `tests/docs/test_vue_pages.py` covering minimal repos, full `.nav.yml` repos, link rewriting, search index, and strict checks.
  Verification: `$ uv run --no-sync pytest -n 0 tests/docs/test_vue_pages.py --no-cov -q`
- [x] 2.2 Implement `src/devops_cli/docs/vue_pages.py` and wire `--renderer` and `--output` on `devops docs site build`.
  Verification: `$ uv run --no-sync pytest -n 0 tests/docs/test_vue_pages.py tests/docs/test_site.py --no-cov -q`
