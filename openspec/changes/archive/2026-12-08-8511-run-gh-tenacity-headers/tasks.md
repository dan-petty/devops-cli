# Tasks

## 1. Behavior

- [x] 1.1 Write failing test for `--include`-only header parsing, `GhApiArgs.include`, `parse_gh_include_output`, `tenacity` retry exhaustion WARNING + INFO logs, final-attempt identity hold, and `Retry-After` exceeding `max_rate_limit_wait`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github/test_github_rate_limiter.py tests/github/test_github_api_metrics.py -q`
- [x] 1.2 Implement `GhApiArgs.include`, `parse_gh_include_output`, `tenacity.Retrying` loop in `run_gh`, standard `json.loads`, shared store parser usage, and clean up removed text scrapers
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/github tests/roadmap/stores --cov=src/devops_cli --cov-fail-under=0 --cov-report=xml -q && UV_COMPILE_BYTECODE=0 uv run diff-cover .data/coverage.xml --compare-branch=origin/main --fail-under=90`

## 2. Documents

- [x] 2.1 Update `constants.py` comments and verify OpenSpec / repository lint checks pass
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
