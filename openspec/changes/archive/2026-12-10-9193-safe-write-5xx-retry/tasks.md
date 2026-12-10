# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests for the safe-write retry and the short last page
  - Verification: `$ uv run pytest tests/github -k "server_error or short_last_page"`
- [x] 1.2 Add `is_safe_to_resend` and use it in the session and in `run_gh`
  - Verification: `$ uv run pytest tests/github/test_github_session.py tests/github/test_github_rate_limiter.py`
- [x] 1.3 Keep a short last page and raise the store to 4096 answers
  - Verification: `$ uv run pytest tests/github`

## 2. Documents

- [x] 2.1 Update the texts that name the old rules
  - Verification: `$ uv run devops docs check`
