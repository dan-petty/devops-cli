## MODIFIED Requirements

### Requirement: Requests stay under an hourly budget
Each pod that runs roadmap work SHALL check `service.github_requests_per_hour` for each GitHub request where the request is sent, in the window of its rate-limit resource that all pods share in `valkey-roadmap`. It SHALL make a request that the last hour has no room for wait until the window has room.

#### Scenario: A round that would pass the budget
- **WHEN** a round has sent requests up to the budget and sends one more
- **THEN** the request waits until the window has room, and the pods send no more requests of that resource than the budget in any hour

### Requirement: A restart keeps what stops the Service
The halt, the GitHub requests of the last hour and the ledger of failed rounds SHALL be in `valkey-roadmap`, so a new pod reads them. A pod SHALL write each request to its window before it sends the request. A run that starts during a halt SHALL start no round. A ledger record that cannot be read SHALL end the read with an error that names the record.

#### Scenario: A pod stops in the middle of a round
- **WHEN** a pod sends 3 requests of a round and stops before the round ends
- **THEN** the window of the next pod holds 3 requests

#### Scenario: A halt and a failed job
- **WHEN** one pod writes the halt, a job fails its limit of rounds, and a new pod starts
- **THEN** the new pod starts no round, and after a person clears the halt, the next round does not run the job

#### Scenario: A record that cannot be read
- **WHEN** the ledger record holds text that is not a record
- **THEN** the read fails with an error whose details name the record

### Requirement: A round reads at most one page of comments
A round SHALL read one listing of the comments of its repository for all its jobs that need it. The listing is newest first. It starts at the oldest last success among those jobs, or at the first comment when one of them never succeeded. The round SHALL stop at the first comment of a person or after the newest 100 comments, whichever comes first.

#### Scenario: Three failed jobs in one round
- **WHEN** three jobs have each failed a round, and a poll follows
- **THEN** the round asks the store for the comments once, and takes no more comment than the first of a person

#### Scenario: Only comments of a bot
- **WHEN** a job has failed its limit of rounds, a bot made 250 comments after its last success, and a poll follows
- **THEN** the round takes 100 comments, and the job does not run

#### Scenario: A failed read
- **WHEN** a job has failed a round, and the read of the comments fails in the next round
- **THEN** the round ends with the error of the read, and the job does not run. Its count of failed rounds stays as it was

### Requirement: A round reads comments only for a job that failed
A round SHALL read the comments only when a job that may run in it holds a failed round. A round that a webhook started SHALL read them as a poll does, so the input of a job is the same in both. A round with no failed job and a dry run SHALL read no comment. A read that fails SHALL count as no failed round of a job.

#### Scenario: No failed job
- **WHEN** no job has failed a round, and a poll follows
- **THEN** the round does not read the comments

#### Scenario: A round that a webhook started
- **WHEN** a job has failed its limit of rounds, a person comments, and webhook rounds and polls follow in turn while the job still fails
- **THEN** the job runs for its limit of rounds and then does not run

#### Scenario: A dry run
- **WHEN** a job has failed its limit of rounds and a round runs with `dry_run`
- **THEN** the round does not read the comments

### Requirement: No new work starts once the Service stops
When the process stops, no round SHALL start a row, and the stage and refine rows SHALL start no next item. A row that the stop keeps from its start SHALL count no job and no failed round, and SHALL stay due.

#### Scenario: A row after the stop
- **WHEN** the Service stops during the first row of a round
- **THEN** the next due row does not start, the round ends with the stop error, that row counts no job, and the next round runs it

#### Scenario: A stage item after the stop
- **WHEN** the Service stops while the stage job plans the first of three items
- **THEN** the first item gets its draft pull request, no other item is planned, and no item holds a failure

#### Scenario: A refine item after the stop
- **WHEN** the Service stops while the refine job refines the first of three items
- **THEN** the first item is written, the round ends with the stop error, and the next round takes the other two items

### Requirement: The Service shows each state record that it could not write
`devops_cli_service_state_unkept` SHALL be 1, with the label `record` set to `budget`, `halt` or `ledger`, after the last write of that record failed, and 0 after the next write of that record that works. A failed write SHALL stay one error log line, and the Service MUST NOT raise from the write. The Service SHALL set the gauge to 0 for each `StateRecord` when it starts, so each series exists before the first write of its record.

#### Scenario: A budget write error
- **WHEN** the budget record cannot be written and a request is admitted, then the record can be written and the next request is admitted
- **THEN** `admit` raises nothing, one error log line names the record, the series `budget` reads 1, then 0, and the series of the other records do not exist

#### Scenario: A halt write error
- **WHEN** GitHub refuses the identity and the halt record cannot be written
- **THEN** the Service is halted in memory, and the series `halt` reads 1

#### Scenario: A ledger write error
- **WHEN** a job fails a round and the ledger record cannot be written, then the record can be written and the job succeeds
- **THEN** the round is counted in memory, the series `ledger` reads 1, then 0

#### Scenario: A record that cannot be read
- **WHEN** the ledger record holds text that is not a record
- **THEN** the read fails with an error whose details name the record, and no series of the gauge changes

#### Scenario: A Service that starts with no write
- **WHEN** an offline test starts the Service and writes no state record
- **THEN** the series of `devops_cli_service_state_unkept` of each `StateRecord` reads 0

## REMOVED Requirements

### Requirement: The budget counts the requests that GitHub counts
**Reason**: The shared windows of the pods give no place back, and the budget file and the poll interval are gone (#11135).
**Migration**: The requirement "Pods share the request windows of an installation" of `roadmap-state/coordination` holds the rule for a 304 answer.

### Requirement: A stop of the Service drains in two bounded phases
**Reason**: The Service runs no round, so a stop has nothing to drain (#4575, #11135).
**Migration**: The requirement "Immediate stateless router shutdown" of `roadmap-service-deployment` holds the stop and the grace period.

### Requirement: One lane reads the open work of a repository
**Reason**: No interval depends on an idle repository, so no job reads the open work after a round (#11135).
**Migration**: None.
