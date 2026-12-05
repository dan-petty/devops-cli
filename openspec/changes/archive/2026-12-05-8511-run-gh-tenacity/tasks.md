# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/github/test_github_rate_limiter.py` for the ledger that header-like text does not change, for 3 attempts with 2 backoff waits, a hold and 1 WARNING, for a Retry-After header past `max_rate_limit_wait`, for `parse_gh_include_output`, for the `include` flag and for the non-JSON rate-limit body
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_rate_limiter.py`
- [x] 1.2 Move `run_gh` to `tenacity`, add `parse_gh_include_output` and the `include` flag, read headers only from `gh api --include`, read Retry-After from the headers, use `json.loads` in place of `extract_json_payload` and use the include parser in `GitHubRoadmapStore`
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 4 tests/github tests/roadmap/stores`
- [x] 1.3 Cover the retry paths with no attempt, a plain failure and a wait of 0
  - Kind: behavior.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_rate_limiter.py -k retry_path`

## 2. Documents

- [x] 2.1 Fix the `session_transport` docstring, the comment of `config/constants.py` that names `extract_retry_after`, and the delta of `github-api-metrics`
  - Kind: documents.
  - Verification: `$ ! git grep -n extract_json_payload src/ tests/`
