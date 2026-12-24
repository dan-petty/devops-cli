## MODIFIED Requirements

### Requirement: Requests stay under an hourly budget
The Service SHALL check `service.github_requests_per_hour` for each GitHub request where the request is sent, SHALL make a request that the last hour has no room for wait until the window has room or the wait limit of its request scope ends the wait, SHALL start no round while the window is full, SHALL run the held triggers as one round for each lane of each repository when the window has room, and SHALL poll no faster than the budget pays for at the measured cost of a round.

#### Scenario: A spent budget
- **WHEN** the requests of the last hour are as many as the budget
- **THEN** a trigger that arrives starts no round until an hour has passed since the oldest of those requests

#### Scenario: A round that would pass the budget
- **WHEN** a round has sent requests up to the budget and sends one more
- **THEN** the request waits until the window has room or the wait limit of its request scope ends the wait, and the Service sends no more than the budget in any hour

#### Scenario: A costly round
- **WHEN** the rounds of one poll cost more than the budget pays for at the configured interval
- **THEN** the next poll comes after the longer interval that the budget gives
