# github-api-metrics Delta Specification

## MODIFIED Requirements

### Requirement: Each throttle is one observation of its wait
Each time devops-cli waits before it sends a refused GitHub request again, it SHALL add one observation of the wait in seconds to `devops_cli_github_throttle_wait_seconds`, with the label `resource`.

#### Scenario: A gh command with a Retry-After
- **WHEN** GitHub refuses the first attempt of `gh api --include repos/<owner>/<repo>` with a rate limit and the header `Retry-After: 7`
- **THEN** `devops_cli_github_throttle_wait_seconds` has one observation of 7 with the `resource` `core`

#### Scenario: A request of the GitHub session with a Retry-After
- **WHEN** GitHub answers the first attempt of `GET /user` with 429 and `retry-after: 1`, and answers the second attempt
- **THEN** `devops_cli_github_throttle_wait_seconds` has one observation of 1 with the `resource` `core`

### Requirement: Session, gh, and refresh rate-limit gauges
The rate limiter SHALL emit the rate-limit gauges for each non-absent header or resource field from GitHub session responses, the output of `gh api --include`, and `GET /rate_limit` refreshes, and SHALL change no gauge when a response carries no rate-limit header.

#### Scenario: Full, partial, headerless, and refresh answers
- **WHEN** A session answer or the output of `gh api --include` carries all five `x-ratelimit-*` headers, a second carries only `remaining` and `limit`, a third carries none, and `GET /rate_limit` returns `graphql` quotas
- **THEN** The gauges update only for the fields present in each answer and remain unchanged for absent fields or headerless answers.

## ADDED Requirements

### Requirement: Only the headers of gh api --include change the quota
The rate limiter SHALL change the quota ledger from the headers of `gh api --include` output only, and a line of any other stdout or of stderr that reads like a rate-limit header SHALL change no ledger value.

#### Scenario: A header-like line in a body
- **WHEN** a `gh` command with no `--include` prints the line `x-ratelimit-remaining: 1` in its body
- **THEN** the ledger keeps its remaining value

### Requirement: Each rate-limit retry and the last failure have a log level
`run_gh` SHALL log each rate-limit retry at INFO and SHALL log the last failed attempt once at WARNING.

#### Scenario: Retries and a final failure
- **WHEN** a fake `gh` refuses 3 attempts with a rate limit and `max_retries` is 2
- **THEN** the log holds 2 INFO retry lines and 1 WARNING line
