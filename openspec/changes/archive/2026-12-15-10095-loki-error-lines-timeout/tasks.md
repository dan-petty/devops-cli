# Tasks

## 1. Tests first (behavior)

- [x] 1.1 Add failing unit tests in `tests/roadmap/project_review/test_review_readers.py` asserting that long regex `topk(..., sum ... count_over_time(... [172800s]))` queries are sliced into `<= 43200s` sub-queries, summed accurately, and ranked by `topk`, while short or literal single-stream queries remain 1 request.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_readers.py --no-cov -q`

## 2. Implementation (behavior)

- [x] 2.1 Implement bounded time-slicing and exact vector summation in `read_loki()` in `src/devops_cli/roadmap/project_review/readers.py`.
  Verification: `$ uv run --no-sync pytest -n 0 tests/roadmap/project_review/test_review_readers.py --cov=devops_cli.roadmap.project_review.readers --cov-report=term-missing -q`
