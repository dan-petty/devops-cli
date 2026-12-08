# Design

## Decisions
1. **Per-call `tenacity.Retrying` with late-bound `clock.sleep`**: `_run_gh_retry_loop` builds `Retrying` per call using `functools.partial`, `stop_after_attempt(max(1, max_retries + 1))`, late-bound `sleep=lambda seconds: clock.sleep(seconds)`, and a single per-attempt evaluation in the `retry` predicate so `limiter.hold_requests(backoff)` runs on every rate-limited attempt (including the final attempt) before `stop` halts further retries. `before_sleep` logs at `INFO` and calls `limiter.record_throttle`, and `retry_error_callback` logs at `WARNING` and returns the final `CompletedProcess` when retries are exhausted on a rate limit.
2. **One shared `--include` parser (`parse_gh_include_output`)**: Checks that normalized stdout starts with an `HTTP/` status line with a numeric status token, partitions head and body at `\n\n`, parses headers with `email.parser.HeaderParser`, and returns `(status, lowercased_headers, body)`. Both `rate_limiter.py` and `github_store._parse_revalidate_response` share this helper.
3. **Structured `--include` flag detection via `GhApiArgs.include`**: `rate_limiter.py` inspects `GhApiArgs.include` rather than re-parsing CLI flags, so only `gh api -i` / `gh api --include` stdout headers update quotas or supply `Retry-After` (via `parse_rate_limit_headers` and `core.retry_after.parse_retry_after`). Plain bodies and `stderr` never supply headers.
4. **Strict JSON parsing**: `rate_limiter.py` and `projects.py` parse JSON via `json.loads` on clean bodies (after stripping any `--include` header block when present in `rate_limiter.py`), removing `extract_json_payload`. `calculate_backoff_delay` and `extract_retry_after` are removed in favor of `retry_delay(retry_after, ...)`.

## Rejected alternatives
- **Keeping `extract_retry_after` regex fallback on `stderr`**: Rejected because `gh` writes errors on `stderr` without HTTP headers and regex matching caused false holds when text/titles contained `retry-after` phrases.
- **Scanning stdout for `HTTP/` prefixes without checking `GhApiArgs.include`**: Rejected because issue or PR comments displayed as raw bodies could start with `HTTP/`; requiring `GhApiArgs.include` guarantees headers come only from HTTP responses.
- **Replacing Mattermost `_extract_json_payload` in this change**: Deferred to open issue `#8731` to keep scope one issue per PR.
