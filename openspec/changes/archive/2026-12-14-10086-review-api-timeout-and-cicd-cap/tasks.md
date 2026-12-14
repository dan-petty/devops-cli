# Tasks

## 1. Behavior

- [x] 1.1 Add failing regression tests for `ModelTimeoutError`/`ModelAPIError` narrative fallback and high-volume CI/CD time-slicing past the 10-page cap
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_narrative.py tests/roadmap/project_review/test_review_presentation.py`
- [x] 1.2 Catch `ModelAPIError` and `UserError` in `generate_review_narrative()` so API timeouts and HTTP errors emit fallback narrative
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_narrative.py`
- [x] 1.3 Add bounded time-slicing, run deduplication, and sampling disclosure in `collect_ci_cd()` and `build_ci_cd_context()`
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_presentation.py`

## 2. Verification

- [x] 2.1 Run ruff, mypy, ty, diff-cover, and docs check
  - Verification: `$ uv run pre-commit run --all-files && uv run devops docs check`
