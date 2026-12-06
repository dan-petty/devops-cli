# Tasks

## 1. Fail-first tests

- [x] 1.1 Add failing tests for cited body URL auto-fetching, empty/failed fetch handling, unlisted URL exclusion, trailing-slash normalization, page-fetch-off fallback, and separate round limit in `tests/roadmap/refine/test_roadmap_refine_investigation.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_investigation.py`

## 2. Implementation & Docs

- [x] 2.1 Implement `_url_allowed` and `_fetch_cited_body_urls` in `src/devops_cli/roadmap/refine/refine.py` and document the rule in `docs/roadmap/refine.md`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/ tests/docs/test_docs.py tests/invariants/ && make lint`
