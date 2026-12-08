# Proposal: #8511

## Why
`run_gh` drives its retry loop by hand instead of using `tenacity.Retrying` and parses rate-limit and `Retry-After` headers line by line from both `stdout` and `stderr`, even on plain bodies or errors. Issue and pull request bodies that contain header-like text or prose such as `Retry-After: 99` can pollute the rate-limit ledger or trigger bogus waits. Meanwhile, `projects.py` and `rate_limiter.py` scan for `{` or `[` with `extract_json_payload` instead of parsing JSON directly with `json.loads`, and `_parse_revalidate_response` in `github_store.py` duplicates HTTP `--include` response parsing.

## What Changes
- Replace the manual `for attempt in range(max_retries + 1)` retry loop in `run_gh` with `tenacity.Retrying`, keeping identity request holds on every rate-limited attempt (including the final attempt), `clock.sleep`, INFO retry logs, and a WARNING log when retries are exhausted.
- Add `include: bool = False` to `GhApiArgs` in `request_classifier.py` so `rate_limiter.py` knows when `gh api` ran with `-i` / `--include`.
- Parse HTTP status, lower-cased headers, and body in one shared `parse_gh_include_output` helper (using `str.partition` and `email.parser.HeaderParser`), used by both `rate_limiter.py` and `_parse_revalidate_response` in `github_store.py`.
- Read rate-limit and `Retry-After` headers only when `gh api` ran with `-i` / `--include` and stdout starts with an `HTTP/` status line; never scrape headers or `Retry-After` prose from plain bodies or `stderr`.
- Replace `extract_json_payload` in `projects.py` and `rate_limiter.py` with `json.loads`, and remove `_parse_header_line`, `_process_header_metrics`, `extract_retry_after`, `calculate_backoff_delay`, and `extract_json_payload` from `rate_limiter.py`.
- Note: Mattermost `_extract_json_payload` moves separately in `#8731`.

## Capabilities
### New Capabilities
- `github-run-gh-retry`: `tenacity`-backed rate-limit retries and `--include`-only header parsing in `run_gh`.

### Modified Capabilities
- `github-api-metrics`: Specify `-i` on the `gh api` Retry-After throttle scenario.

## Impact
- Code: `src/devops_cli/github/request_classifier.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/projects.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/config/constants.py`.
- Tests: `tests/github/test_github_rate_limiter.py`, `tests/github/test_github_api_metrics.py`.

## Feasibility
Confirmed against `src/devops_cli/github/rate_limiter.py` (`_run_gh_retry_loop`, `_handle_attempt_backoff`, `_parse_rate_limit_from_output`, `extract_retry_after`, `extract_json_payload`), `src/devops_cli/github/request_classifier.py` (`GhApiArgs`, `parse_gh_api_args`), `src/devops_cli/core/retry_after.py` (`parse_retry_after` already on `main`), and `src/devops_cli/roadmap/stores/github_store.py` (`_parse_revalidate_response`). Mattermost work is tracked separately in open issue `#8731`.

## Existing Tool Considered
- `tenacity.Retrying` (`stop_after_attempt`, `retry`, `wait`, `before_sleep`, `retry_error_callback`, late-bound `clock.sleep`) for retry control.
- Stdlib `email.parser.HeaderParser` and `str.partition` for HTTP `--include` headers.
- Existing `devops_cli.core.retry_after.parse_retry_after` (`urllib3.util.Retry.parse_retry_after`) for RFC 9110 `Retry-After` header parsing.
- Stdlib `json.loads` for GraphQL, `/rate_limit`, and `projects.py` JSON responses.
