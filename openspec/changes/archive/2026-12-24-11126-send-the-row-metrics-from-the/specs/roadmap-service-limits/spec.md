## MODIFIED Requirements

### Requirement: A refused identity stops the Service
When a round fails because GitHub refused the Service's identity, the Service SHALL start no round for any repository or lane, also after a restart, until a person removes its halt record and restarts it, SHALL send no later job of the failed round, and SHALL report the refusal once with one error log line that names the identity.

#### Scenario: A suspended account
- **WHEN** a job fails with `gh: Sorry. Your account was suspended. (HTTP 403)` and triggers keep arriving for every repository
- **THEN** no other job starts, and exactly one error line names the account

#### Scenario: Another failure
- **WHEN** a round fails for a reason that is not a refused identity
- **THEN** the Service starts later rounds as usual

### Requirement: A suspended installation and a header-less 403 to a write are refusals
The Service SHALL read as a refused identity a reply that says the App installation is suspended, and a 403 to a write whose answer is no rate limit and has no `x-ratelimit-*` header.

#### Scenario: A suspended installation
- **WHEN** a job's write through gh fails with `gh: This installation has been suspended (HTTP 403)`
- **THEN** the Service halts, and one error log line names the identity

#### Scenario: A write refused with no rate-limit header
- **WHEN** a job's write through the GitHub session gets a 403 whose answer has no `x-ratelimit-*` header, no `retry-after` header and a message that names no rate limit
- **THEN** the Service halts, and one error log line names the identity

#### Scenario: A token mint of a suspended installation
- **WHEN** the token mint gets a 403 with the message `This installation has been suspended` and no rate-limit header
- **THEN** the fetch raises `GitHubUnauthenticatedError`, and the Service halts

### Requirement: A restart keeps what stops the Service
The Service SHALL keep its halt, the GitHub requests of its budget window and its ledger of failed rounds in files in the `roadmap` directory of its data directory, and a Service that starts SHALL read them back. It SHALL write each request to the budget file when it sends the request. A Service that starts halted SHALL start no round. A file that cannot be read SHALL stop the start with an error that names it.

#### Scenario: A pod stops in the middle of a round
- **WHEN** the Service sends 3 requests of a round and the pod stops before the round ends
- **THEN** the budget file holds 3 requests, and the Service that starts next has spent 3 requests

#### Scenario: A restart over the same volume
- **WHEN** a Service halts after 60 requests in the window, a job fails its limit of rounds, and a new Service starts over the same directory with its request count and its metrics at zero
- **THEN** the new Service is halted, its budget has spent 60 requests, and the job does not run at the next poll

#### Scenario: A record that cannot be read
- **WHEN** the budget record or the ledger record holds text that is not a record
- **THEN** the start fails with an error whose details name the file
