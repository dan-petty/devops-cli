# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for store kinds, UTF-8 text types, site nav link, and review publishing (`tests/roadmap/project_review/test_review_publish.py`, `tests/store/test_store_kinds_and_queue.py`, `tests/docs/test_site.py`)
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/test_review_publish.py tests/store/test_store_kinds_and_queue.py tests/docs/test_site.py`
- [x] 1.2 Implement store kinds/charset/timeouts, `src/devops_cli/roadmap/project_review/publish.py`, CLI wiring, and docs site `--project-review-url` + `.github/workflows/pages.yml`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/project_review/ tests/store/ tests/docs/ && uv run pre-commit run actionlint --hook-stage manual --files .github/workflows/pages.yml`

## 2. Documents

- [x] 2.1 Regenerate CLI/config documentation and validate `make lint`
  - Verification: `$ uv run devops docs check && make lint`
