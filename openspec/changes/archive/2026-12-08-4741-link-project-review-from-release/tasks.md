# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for release review rendering, replacement, feed compatibility, and CLI exit behavior
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_release_review.py`
- [x] 1.2 Implement `src/devops_cli/roadmap/release_review.py` and `review-link` job in `.github/workflows/publish.yml`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_release_review.py && uv run pre-commit run actionlint --hook-stage manual --files .github/workflows/publish.yml && uv run pre-commit run zizmor --hook-stage manual --files .github/workflows/publish.yml`

## 2. Documents

- [x] 2.1 Update `RELEASE_CYCLE.md` (`When a Publish Job Fails`)
  - Verification: `$ uv run devops docs check`
