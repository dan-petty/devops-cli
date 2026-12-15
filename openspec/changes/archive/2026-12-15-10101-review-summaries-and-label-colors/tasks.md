# Tasks

## 1. Tests first (behavior)

- [x] 1.1 Add failing unit tests in `tests/roadmap/project_review/test_review_page.py` asserting distinct series colors on `chart-work-by-label`, executive summary highlight bullets covering outages/reliability, project direction, performance, and evals, no `Source` columns, and per-section summaries on every visible section.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_page.py --no-cov -q`

## 2. Implementation (behavior)

- [x] 2.1 Fix `chart-work-by-label` `Issues opened` color to `cat4`, implement `build_executive_highlights` and per-section summary builders in `summaries.py`, wire them in `page.py`, and render them cleanly in `review.html.j2` without `Source` columns.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/ --cov=devops_cli.roadmap.project_review.summaries --cov-fail-under=90 -q`
