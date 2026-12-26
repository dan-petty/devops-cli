## MODIFIED Requirements

### Requirement: Watch maintains a ledger with failed head backoff
The watch row SHALL keep a ledger recording the pull request number, head SHA, verdict, and next read time. It SHALL NOT re-read checks for a failed head within 30 minutes unless the head commit or base branch moves. A due pull request that got no Job because an exception ended the fix-checks round, or because GitHub did not give its head, SHALL have no new next read time. One that the round holds on purpose SHALL keep it.

#### Scenario: Failed head is not re-read within 30 minutes
- **WHEN** a pull request head has failed checks and 10 minutes have elapsed
- **THEN** the row skips re-reading the checks and keeps the existing verdict

#### Scenario: Head change clears the backoff
- **WHEN** a new commit is pushed to a previously failed pull request
- **THEN** the row reads the new head immediately

#### Scenario: The cluster refuses the start of a fix Job
- **WHEN** a round has two pull requests with a due `fix_checks` step, and the Kubernetes API refuses the create of the first or of the second Job
- **THEN** the round goes on with an empty result of the fix-checks round, the ledger holds no `next_read_at` for each pull request with no Job, a pull request whose Job started keeps its `next_read_at`, and a round 5 minutes later starts each missing Job and no second Job

#### Scenario: A stop signal in the fix-checks round
- **WHEN** `AttemptKilled` is raised at the first start, between two starts, or after the API made the second Job
- **THEN** `AttemptKilled` propagates, the ledger holds no `next_read_at` for each pull request whose start did not end, and the next round leaves one Job for each pull request

#### Scenario: GitHub does not give the head before the start
- **WHEN** the read of the current head of a due pull request fails before the start of its fix Job
- **THEN** the round starts the Jobs of the other due pull requests, the ledger holds no `next_read_at` for that pull request, and a round 5 minutes later starts its Job

#### Scenario: The pull request is closed or its head moved
- **WHEN** the read before the start gives a closed pull request or another head
- **THEN** the round starts no Job and the entry keeps its `next_read_at`
