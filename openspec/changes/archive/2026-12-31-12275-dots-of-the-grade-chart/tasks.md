# Tasks

- [x] 1. Test in a browser that each graded job has its point and its interval in its row
  - Verification: `$ uv run pytest -m browser tests/roadmap/project_review/test_review_page_browser.py`
- [x] 2. Draw the chart as horizontal bars with a point for each value, and use one filter for the page and the chart file
  - Verification: `$ uv run pytest tests/roadmap/project_review && make web-ui-check`
