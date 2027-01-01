# Spec Delta

## MODIFIED Requirements

### Requirement: The wait for the request limit has a limit
`RateLimitWait` SHALL make at most `CONST_AI_RATE_LIMIT_ATTEMPTS` sends of one call, which is 5, and the count SHALL NOT depend on `ai.max_retries`. When the wait is longer than 2 windows, or ends after the deadline of the call, the run SHALL raise the HTTP 429 with no wait. An error frame with code 429 in an open stream SHALL keep the rule of each other frame. When the caller of `chat_structured` gives `timeout`, that time SHALL be the deadline of each model request, so no wait ends after it.

#### Scenario: The limit does not reset
- **WHEN** the fake gateway answers each call with HTTP 429 and `retry-after: 60`
- **THEN** the run raises `ModelRateLimitError` after 5 calls and 4 waits

#### Scenario: A wait that does not fit
- **WHEN** `retry-after` is 60 and the deadline of the call is 30 s, or `retry-after` is 300
- **THEN** the run raises `ModelRateLimitError` after 1 call and no wait

#### Scenario: An error frame in an open stream
- **WHEN** `ai.max_retries` is 1 and the fake gateway answers each streamed call with status 200 and an error frame with code 429
- **THEN** the gateway got 2 calls with no wait between them, and the run raises `ModelHTTPError`

#### Scenario: A proposal of intake under a lasting limit
- **WHEN** the gateway answers each call of `GatewayIntakeModel.propose` with HTTP 429 and `retry-after: 60`, with the default limits of `roadmap.intake`
- **THEN** the gateway got 3 calls, the proposal ends inside `total_timeout_s`, and its error names `propose` and HTTP 429

#### Scenario: A judge call near the end of the consolidate run
- **WHEN** 61 s are left before the deadline of the run, and the gateway answers each call with HTTP 429 and `retry-after: 60`
- **THEN** the gateway got 1 call, and the judge raises `ModelGatewayUnreachableError` before the deadline
