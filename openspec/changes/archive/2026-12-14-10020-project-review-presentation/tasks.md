# Tasks

## 1. Behavior

- [x] 1.1 Add pinned Chart.js bundle, `report.js` runtime, `assets.py`, and `report-assets` store kinds
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_presentation.py tests/store/test_store_kinds_and_queue.py`
- [x] 1.2 Add CI/CD baseline collector (`cicd.py`), multi-window history comparator (`history.py`), and work breakdown catalog facts
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_catalog.py tests/roadmap/project_review/test_review_presentation.py`
- [x] 1.3 Rebuild project review HTML/CSS presentation (`presentation.py`, `page.py`, `review.html.j2`, `report.css`) and store/repo index pages (`store/indexes.py`, `publish.py`)
  - Verification: `$ uv run --extra review pytest tests/design/ tests/store/ tests/roadmap/project_review/`

## 2. Documents

- [x] 2.1 Update `roadmap-project-review-page` specification via OpenSpec delta and verify generated docs
  - Verification: `$ uv run devops docs check`
