# Design

## Decisions

- `_gh_retrying` builds a `Retrying` in each `run_gh` call, because the stop reads the `max_retries` of the call, the wait reads the resource of the call, and `clock.sleep` is read at call time so the clock seam stays late-bound. The attempt is `functools.partial(_execute_gh_single_attempt, ...)`.
- The retry rule is `retry_if_result`: the exit status is not 0 and `limiter.is_rate_limit_error(stderr)` is true. An exception from an attempt goes to the caller unchanged.
- The wait calls `calculate_backoff_delay`, holds the identity when the wait is above 0 and returns it. Tenacity runs the wait before the stop, so each rate-limited attempt holds, the last one too. A wait past `max_rate_limit_wait` raises `GitHubRateLimitError` out of the wait.
- The stop is one function: more than `max_retries` attempts, or an upcoming sleep of 0 or less. `max_retries < 0` makes no attempt and returns exit status 1, as before.
- `before_sleep` logs each retry at INFO and records the throttle. `retry_error_callback` logs the last failed attempt at WARNING and returns its result.
- `parse_gh_include_output` uses `str.partition` and `email.parser.HeaderParser`, and returns lower-case header names. `_post_process_run` calls it only when `parse_gh_api_args(...).include` is true.
- `extract_retry_after(headers)` reads the header with the existing `parse_retry_after` of `github/error_classifier.py`. It sets no cap, so `max_rate_limit_wait` refuses a long wait.
- `projects.py` keeps one helper, `_json_or_none`, in place of 8 repeated try blocks around `json.loads`.

## Rejected alternatives

- Keep the stderr "retry after N" regex in `error_classifier.py`: rejected because no recorded `gh` output or source in the repository shows that `gh` writes that text, and the include header covers the GitHub header.
- Import `core/retry_after.parse_retry_after`: rejected because `core/retry_after.py` is not in the repository (`ls src/devops_cli/core`), and `parse_retry_after` of `github/error_classifier.py` already parses seconds and HTTP dates.
- Keep `_run_gh_retry_loop` and only add logging: rejected because the loop is the code that this issue replaces, and `tenacity` is pinned already.
- Move `_revalidate_issue` to the gidgethub `cache=` option: out of scope; the issue asks for its own item.
- The mattermost steps (`json.loads` in `mattermost_bootstrap.py`, the `is_bot` pick of the admin user and their tests): moved to #8731 by the refined plan of #8511, because they wait on a proof of the mmctl JSON output.
