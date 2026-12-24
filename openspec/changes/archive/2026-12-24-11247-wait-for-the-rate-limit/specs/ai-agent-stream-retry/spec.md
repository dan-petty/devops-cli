## ADDED Requirements

### Requirement: A call over the request limit waits and goes again
When the gateway answers a model call of an agent run with HTTP 429, the capability `RateLimitWait` SHALL wait for `retry-after` and SHALL send the same call again, streamed or not. With no `retry-after`, it SHALL wait for 1 to 2 windows of `CONST_AI_RATE_LIMIT_WINDOW_SECONDS`, which is 60 s. Each wait SHALL write one line to the log with its seconds.

#### Scenario: The limit resets
- **WHEN** a fake gateway answers a streamed or a whole call with HTTP 429 and `retry-after: 60` two times, and then with a reply
- **THEN** the run returns the reply after 3 calls and 2 waits of 60 s, and the log holds one line for each wait

#### Scenario: An answer with no header
- **WHEN** the fake gateway answers the first call with HTTP 429 and no `retry-after`, and the second call with a reply
- **THEN** the run returns the reply after 1 wait of 60 s to 120 s

#### Scenario: The work of the run stays
- **WHEN** the gateway answers the call after a tool call of the implement agent or of the stage agent with HTTP 429 and `retry-after: 60`
- **THEN** the run waits, sends the call again with the result of the tool, and ends with the reply

### Requirement: The wait for the request limit has a limit
`RateLimitWait` SHALL make at most `CONST_AI_RATE_LIMIT_ATTEMPTS` sends of one call, which is 5, and the count SHALL NOT depend on `ai.max_retries`. When the wait is longer than 2 windows, or ends after the deadline of the call, the run SHALL raise the HTTP 429 with no wait. An error frame with code 429 in an open stream SHALL keep the rule of each other frame. When the caller of `chat_structured` gives `timeout`, that time SHALL be the deadline of each model request, so no wait ends after it.

#### Scenario: The limit does not reset
- **WHEN** the fake gateway answers each call with HTTP 429 and `retry-after: 60`
- **THEN** the run raises `ModelRateLimitError` after 5 calls and 4 waits

#### Scenario: A wait that does not fit
- **WHEN** `retry-after` is 60 and the deadline of the call is 30 s, or `retry-after` is 3600
- **THEN** the run raises `ModelRateLimitError` after 1 call and no wait

#### Scenario: An error frame in an open stream
- **WHEN** `ai.max_retries` is 1 and the fake gateway answers each streamed call with status 200 and an error frame with code 429
- **THEN** the gateway got 2 calls with no wait between them, and the run raises `ModelHTTPError`

#### Scenario: A proposal of intake under a lasting limit
- **WHEN** the gateway answers each call of `GatewayIntakeModel.propose` with HTTP 429 and `retry-after: 60`, with the default limits of `roadmap.intake`
- **THEN** the gateway got 2 calls, the proposal ends inside `total_timeout_s`, and its error names `propose` and HTTP 429

#### Scenario: A judge call near the end of the consolidate run
- **WHEN** 61 s are left before the deadline of the run, and the gateway answers each call with HTTP 429 and `retry-after: 60`
- **THEN** the gateway got 1 call, and the judge raises `ModelGatewayUnreachableError` before the deadline

## MODIFIED Requirements

### Requirement: Bounded retry attempts
The pydantic-ai model of a gateway chat group SHALL send a call that did not reach the gateway, or whose stream failed before its first event, at most `ai.max_retries` + 1 times, with no wait between the sends. When each send fails, it SHALL raise the error of the last send, not a `FallbackExceptionGroup`. The OpenAI SDK under it SHALL make no retry of its own.

#### Scenario: Retry limit reached
- **WHEN** `ai.max_retries` is 2 and each connect fails
- **THEN** the transport saw 3 calls, and the run raises `ModelConnectionError` with the phase `connect`

#### Scenario: Each stream fails before its first event
- **WHEN** `ai.max_retries` is 1 and the fake gateway answers each streamed call with status 200 and an error frame with code 408
- **THEN** the gateway got 2 calls, and the run raises `ModelHTTPError` with status 408

### Requirement: Non-retryable failures
The pydantic-ai model of a gateway chat group MUST NOT send a call again when the gateway answered it with an HTTP status other than 429, because the gateway retried it already. A `retry-after` header SHALL NOT change this.

#### Scenario: The gateway answers 503
- **WHEN** `ai.max_retries` is 3 and the fake gateway answers a streamed call with status 503 or 500 and `retry-after: 1`
- **THEN** the gateway got 1 call, and the run raises `ModelHTTPError` with that status

#### Scenario: A spent budget
- **WHEN** the fake gateway answers a call with status 422, which LiteLLM sends for a spent budget
- **THEN** the gateway got 1 call, and the run raises `ModelHTTPError` with status 422

#### Scenario: Authentication failure
- **WHEN** the fake gateway answers a call with status 401
- **THEN** the gateway got 1 call, and the run raises `ModelHTTPError` with status 401
