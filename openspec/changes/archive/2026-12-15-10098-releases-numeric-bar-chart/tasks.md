# Tasks

## 1. Replace doughnut chart with numeric bar chart (behavior)

- [x] 1.1 Assert zero pie/doughnut charts and `horizontal-bar` for `chart-work-releases` in `tests/roadmap/project_review/test_review_presentation.py`.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_presentation.py --no-cov -q`
- [x] 1.2 Switch `chart-work-releases` to `horizontal-bar`, add `barValueLabelsPlugin` in `web/src/chartRenderer.ts`, and rebuild `make web-ui`.
  Verification: `$ make web-ui && uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_presentation.py --no-cov -q`
