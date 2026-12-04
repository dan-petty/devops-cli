## ADDED Requirements

### Requirement: A rate-limited exchange holds the installation's requests

An exchange of the App JWT for an installation token that GitHub rate-limits SHALL record a hold on the installation's quota ledger, and every request of that installation that needs a new exchange SHALL wait that hold before it goes. A request that a valid kept token serves SHALL wait no hold. The hold lasts the `retry-after` seconds that GitHub named in its answer.

#### Scenario: A 429 with retry-after holds the next exchange

- **WHEN** The fake API answers the first token exchange with 429 and `retry-after: 30`, and five requests use the GitHub session with a fake clock.
- **THEN** The first exchange raises the rate-limit error, no second exchange starts before 30 fake seconds pass, and the five requests cause exactly two exchanges.

#### Scenario: A valid kept token waits no hold

- **WHEN** A hold is recorded on the ledger of the installation, and a request finds a valid kept token.
- **THEN** The request gets the kept token at once and the fake clock records no wait.

### Requirement: An exchange that names no wait holds the installation for sixty seconds

An exchange that GitHub rate-limits without a `retry-after` header SHALL hold every request of the installation for the secondary rate wait of 60 seconds.

#### Scenario: A 429 with no retry-after holds sixty seconds

- **WHEN** The fake API answers the first token exchange with 429 and no `retry-after` header, and the test uses a fake clock.
- **THEN** The next exchange starts only after the fake clock advances 60 seconds.

### Requirement: A 403 that names a rate limit holds the installation too

An exchange that GitHub answers with 403 and `retry-after` SHALL raise the rate-limit error, and the next exchange SHALL wait the seconds of that header.

#### Scenario: A 403 with retry-after holds the next exchange

- **WHEN** The fake API answers the first token exchange with 403 and `retry-after: 30`, and the test uses a fake clock.
- **THEN** The next exchange starts only after the fake clock advances 30 seconds.

### Requirement: A rate-limited renewal holds the next exchange

A renewal of a kept installation token that GitHub rate-limits SHALL record the same hold as a first exchange, while the kept token serves until it expires.

#### Scenario: A rate-limited renewal holds the next mint

- **WHEN** The fake API answers the renewal of a kept token with 429 and `retry-after: 30`, and the test uses a fake clock.
- **THEN** The kept token serves the request, and the next exchange starts only after the fake clock advances 30 seconds.

### Requirement: The hold is recorded after the token lock and waited before it

The token getter MUST record the hold of a rate-limited mint after it releases the token lock, and MUST wait the hold before the next mint takes that lock. A limiter refresh that runs a `gh` child MUST finish while a caller waits a hold.

#### Scenario: A refresh that reads the token finishes during the wait

- **WHEN** A test makes the limiter refresh its quota with a fake `gh` child that reads the token, and then requests a token after a recorded hold.
- **THEN** The token getter and the fake child finish, and the next exchange starts after the hold ends.
