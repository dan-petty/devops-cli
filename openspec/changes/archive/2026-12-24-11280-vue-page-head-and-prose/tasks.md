# Tasks

## 1. Behavior

- [x] 1.1 Write the preview tags and the site title once in the head of a page, and read GitHub alerts, in `src/devops_cli/docs/vue_pages.py`
  - Verification: `$ uv run pytest -n 0 tests/docs/test_vue_pages.py -q`
- [x] 1.2 Put the images of a paragraph in a row and style an alert in `src/devops_cli/design/css/docs-site.css`
  - Verification: `$ uv run pytest -n 0 -m browser tests/docs/test_vue_site_layout.py -q`

## 2. Documents

- [x] 2.1 State the settings in `docs/SDLC.md` and the look of badges and alerts in `docs/DESIGN.md`
  - Verification: `$ uv run pytest -n 0 tests/design -q`
