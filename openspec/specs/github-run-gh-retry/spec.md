# github-run-gh-retry Specification

## Purpose

Retry rate-limited `run_gh` invocations through `tenacity.Retrying` and read HTTP headers exclusively from `gh api --include` stdout responses.

## Requirements

### Requirement: Tenacity retry loop
`run_gh` SHALL execute rate-limited retries with `tenacity.Retrying` built per call using `stop_after_attempt(max(1, max_retries + 1))` and a late-bound `clock.sleep` sleep function.

#### Scenario: Rate-limited command retried up to max_retries
- **WHEN** `run_gh` runs with `max_retries=2` and every attempt fails with a rate-limit error on stderr
- **THEN** `run_gh` runs 3 attempts, sleeps twice via `clock.sleep`, logs an INFO message before each retry sleep, and logs a WARNING message when retries are exhausted before returning the final `CompletedProcess`

### Requirement: Hold on each rate-limited attempt
`run_gh` SHALL apply `hold_requests(backoff)` on every rate-limited attempt including the final attempt, while exceeding `max_rate_limit_wait` SHALL raise `GitHubRateLimitError` immediately after one attempt.

#### Scenario: Retry-After exceeds max_rate_limit_wait
- **WHEN** `run_gh` runs `gh api -i` and the response headers contain `Retry-After` greater than `max_rate_limit_wait`
- **THEN** `run_gh` raises `GitHubRateLimitError` after one attempt without sleeping

#### Scenario: Exhausted retries still hold the identity
- **WHEN** `run_gh` exhausts `max_retries` on rate-limited attempts
- **THEN** the identity rate limiter holds subsequent requests for the final attempt's computed backoff

### Requirement: Single include parser from --include stdout only
`parse_gh_include_output` SHALL parse HTTP status, lower-cased headers, and response body via `str.partition` and `email.parser.HeaderParser` only when stdout begins with an `HTTP/` status line, and `run_gh` SHALL invoke header parsing only when `GhApiArgs.include` is true.

#### Scenario: Header-like text without --include updates no quota
- **WHEN** `run_gh` runs a `gh` command without `-i` or `--include` and stdout or stderr contains `X-RateLimit-Remaining: 0` or `Retry-After: 99`
- **THEN** quota values on the rate limiter remain unchanged and no `Retry-After` wait is parsed from text

#### Scenario: Store revalidation shares the include parser
- **WHEN** `GitHubRoadmapStore` revalidates an ETag with `gh api --include`
- **THEN** `_parse_revalidate_response` reads status, ETag, and body from `parse_gh_include_output`

### Requirement: A safe gh api request is sent again after a 5xx
`run_gh` SHALL send a `gh api` request again when its attempt fails with stderr that names an HTTP 5xx and the request is safe to send again: a REST GET, HEAD, PUT, DELETE or PATCH, or a GraphQL query. It SHALL wait from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS`, MUST NOT hold the requests of the identity, and SHALL stop after `max_retries` resends.

#### Scenario: A PATCH gets one 502
- **WHEN** `run_gh` runs `gh api -X PATCH <comment> -f body=x`, and the first attempt fails with `gh: Server Error (HTTP 502)`
- **THEN** `run_gh` runs the command twice, returns the second answer, and holds no request

### Requirement: An unsafe request is sent once after a 5xx
`run_gh` MUST NOT send again a REST POST, a `gh api` request with fields and no method, a GraphQL mutation or a high-level `gh` command after a 5xx.

#### Scenario: A GraphQL mutation gets a 502
- **WHEN** `run_gh` runs `gh api graphql` with a mutation, and the attempt fails with HTTP 502
- **THEN** `run_gh` runs the command once and returns the failure
