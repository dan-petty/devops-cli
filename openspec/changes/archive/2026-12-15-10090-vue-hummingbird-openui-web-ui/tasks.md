# Tasks

## 1. Standard and ADR

- [x] 1.1 Write ADR 0075 (`kind: tool`, amending ADR 0024) and update `docs/DESIGN.md`
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`

## 2. Vue + Hummingbird + OpenUI Bundle

- [x] 2.1 Add pinned frontend devDependencies in `package.json`, create `web/` Vue 3 + Hummingbird + OpenUI + Vite build (`make web-ui`), and generate `assets/ui/devops-ui.css` and `assets/ui/devops-ui.iife.js`
  - Verification: `$ make web-ui && ls -lh src/devops_cli/roadmap/project_review/assets/ui/`

## 3. Page and Index Migration

- [x] 3.1 Migrate `assets.py`, `review.html.j2`, `page.py`, `publish.py`, and `store/indexes.py` to link the shared Hummingbird + Vue + OpenUI bundle with semantic fallback and JSON hydration
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/ tests/store/`

## 4. Verification

- [x] 4.1 Run ADR checks, unit tests, diff-cover, ruff, mypy, ty, and docs check
  - Verification: `$ uv run devops docs check && uv run pre-commit run openspec-validate --all-files`
