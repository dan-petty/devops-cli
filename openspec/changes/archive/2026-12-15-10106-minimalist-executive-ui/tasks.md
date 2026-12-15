# Tasks

## 1. Executive minimalist visual system (behavior)

- [x] 1.1 Refine `web/src/styles.css`, `web/src/theme.ts`, and `web/src/chartRenderer.ts` to remove excessive card borders and bubbly colors, adopt minimalist hairline dividers, underline navigation, dot-and-text semantic indicators, and a curated executive chart palette, then rebuild `make web-ui`.
  Verification: `$ make web-ui && uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_page.py tests/docs/test_vue_pages.py --no-cov -q`
