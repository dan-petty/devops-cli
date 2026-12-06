# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `parse_retry_after`, `ReadRetryPolicy`, pool keys, and `CloudflareClient`
  - Verification: `$ uv run pytest tests/core/test_retry_after.py tests/http/test_retry.py tests/cloudflare/test_client.py tests/commands/test_cloudflare_commands.py`
- [x] 1.2 Implement `core.retry_after`, extend `ReadRetryPolicy` and `http.entry`, and migrate `CloudflareClient`
  - Verification: `$ uv run pytest tests/core/test_retry_after.py tests/http/ tests/cloudflare/ tests/commands/test_cloudflare_commands.py tests/github/test_github_errors.py tests/github/test_github_rate_limiter.py tests/github/test_github_session.py tests/github/test_github_app_identity.py`

## 2. Documents

- [x] 2.1 Validate OpenSpec specs and static checks
  - Verification: `$ uv run mypy --strict src && uv run deptry src && uv lock --check`
