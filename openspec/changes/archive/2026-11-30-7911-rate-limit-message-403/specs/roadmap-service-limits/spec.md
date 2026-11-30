## ADDED Requirements

### Requirement: A 403 whose message names a rate limit is a rate limit
The GitHub session SHALL read a 403 whose message holds a rate-limit phrase of the gh-output table as a rate limit, also with no rate-limit header. It SHALL send the request again at most `DEFAULT_GH_MAX_RETRIES` times and then raise `GitHubRateLimitError`. The Service SHALL NOT read the answer as a refused identity.

#### Scenario: A redelivery write that GitHub rate-limits
- **WHEN** each `POST /app/hook/deliveries/<id>/attempts` gets a 403 with the message `API rate limit exceeded for integration ID 1.` and no rate-limit header
- **THEN** the session sends the first POST three times with a wait of at least `DEFAULT_GH_SECONDARY_RATE_WAIT`, 60 s, before each resend, the `redeliver` row raises `GitHubRateLimitError`, and it sends no POST for the next delivery

#### Scenario: A comment write that GitHub rate-limits
- **WHEN** a job's write through the GitHub session gets that answer
- **THEN** the Service does not halt, and it counts no refused identity

#### Scenario: A token mint that GitHub rate-limits by its message
- **WHEN** the token mint gets that answer
- **THEN** the fetch raises `GitHubRateLimitError`, and the Service halts no lane

#### Scenario: A read that GitHub rate-limits by its message
- **WHEN** each attempt of a GET gets a 403 with the message `API rate limit exceeded for user ID 1.` and no rate-limit header
- **THEN** the session raises `GitHubRateLimitError`

## MODIFIED Requirements

### Requirement: A suspended installation and a header-less 403 to a write are refusals
The Service SHALL read as a refused identity a reply that says the App installation is suspended, and a 403 to a write whose answer is no rate limit and has no `x-ratelimit-*` header.

#### Scenario: A suspended installation
- **WHEN** a job's write through gh fails with `gh: This installation has been suspended (HTTP 403)`
- **THEN** the Service halts, and one metric count names the identity

#### Scenario: A write refused with no rate-limit header
- **WHEN** a job's write through the GitHub session gets a 403 whose answer has no `x-ratelimit-*` header, no `retry-after` header and a message that names no rate limit
- **THEN** the Service halts, and one metric count names the identity

#### Scenario: A token mint of a suspended installation
- **WHEN** the token mint gets a 403 with the message `This installation has been suspended` and no rate-limit header
- **THEN** the fetch raises `GitHubUnauthenticatedError`, and the Service halts
