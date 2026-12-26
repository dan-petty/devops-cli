## RENAMED Requirements

- FROM: `### Requirement: A new input and an entry with no retry time keep the digest rule`
- TO: `### Requirement: A new input runs a suspended job at once`

## MODIFIED Requirements

### Requirement: A job that fails each round is suspended
A roadmap job that failed `service.max_failed_rounds` rounds (default 6) in a row on the same input SHALL NOT run again on that input before its retry time, and a success SHALL clear its count. The ledger SHALL hold, as the cause of each failed round, the failure class of its error (`failure_class_of`); an error that is not an error of the project SHALL have the class `ci_infra`. The log line that suspends a job SHALL name the cause of each of those rounds.

#### Scenario: Polls after the limit
- **WHEN** a job has failed its limit of rounds and only polls follow, before its retry time
- **THEN** the job does not run and the round succeeds

#### Scenario: A webhook after the limit
- **WHEN** a job has failed its limit of rounds, and a webhook trigger with no new input follows, before its retry time
- **THEN** the job does not run and the round succeeds

#### Scenario: The cause of the suspension
- **WHEN** a job with a limit of three rounds fails three rounds in a row, with the errors `GitHubOperationError`, `RoadmapRefineError` and `GitHubOperationError`
- **THEN** the log line that suspends the job names the cause `ci_infra` three times

#### Scenario: The limit follows the setting
- **WHEN** `service.max_failed_rounds` is 4 and a job fails three rounds in a row on the same input
- **THEN** the job is not suspended, and a fourth failed round suspends it

#### Scenario: A plain error
- **WHEN** a job fails with a `ValueError`
- **THEN** the cause of that round is `ci_infra`

### Requirement: The ledger keeps the causes of a job
The entry of a job in `valkey-roadmap` SHALL hold the cause of each failed round, so a new pod reads them. A failed round with no recorded cause SHALL read as `unknown`. With no `roadmap.state.url`, the ledger SHALL keep its entries in the memory of the process only. The ledger MUST NOT write a file.

#### Scenario: A restart keeps the causes
- **WHEN** a ledger records the causes `provider` and `plan_defect` in the store, and a new process makes a ledger over the same store
- **THEN** the new ledger holds those two causes in that order

#### Scenario: An entry with no causes
- **WHEN** the store holds an entry of a job at the limit, with no causes
- **THEN** the cause of each failed round reads as `unknown`

### Requirement: A suspended job runs a probe round after its wait
At or past its limit of failed rounds on one input, a job's ledger entry SHALL get `retry_after`: the time of the round plus `RETRY_AFTER` of the class of the last failure. A job past that time, or past a lowered limit with no `retry_after`, SHALL run one probe round with no new input. A failed probe round SHALL add 1 to the count and set a new `retry_after`. A successful one SHALL clear the entry. A round below the limit SHALL set no `retry_after`.

#### Scenario: The wait of a provider failure
- **WHEN** a job fails its limit of rounds with the class `provider` at 13:30, and polls follow with no new input
- **THEN** the job does not run in the polls before 14:30 and runs in the first poll from 14:30

#### Scenario: The wait of a parser failure
- **WHEN** a job fails its limit of rounds with the class `parser` at 13:30
- **THEN** the job runs in the first poll from 19:30

#### Scenario: A class with no wait
- **WHEN** a job fails its limit of rounds with the class `head_moved`
- **THEN** the job runs in the next round

#### Scenario: A probe round that fails
- **WHEN** the probe round of a job fails on the same input
- **THEN** the count is the limit plus 1 and `retry_after` is the time of that round plus the wait of the class, and the job does not run before it

#### Scenario: A person lowers the limit
- **WHEN** a job failed 4 rounds with the limit 6, a person sets `service.max_failed_rounds` to 3, and a poll follows with no new input
- **THEN** the job runs one probe round, and a failure of it sets `retry_after`, sets the gauge of the suspended job to 1 and writes the log line that suspends the job

#### Scenario: A probe round that succeeds
- **WHEN** the probe round of a job succeeds
- **THEN** the ledger holds no entry for the job, and the next failures count from 1

### Requirement: A new input runs a suspended job at once
A new input SHALL run a suspended job at once, before its `retry_after`, and a failure on a new input SHALL restart the count at 1 with no `retry_after`. A poll or a webhook alone SHALL bring no new input to any row.

#### Scenario: A new input before the time
- **WHEN** a person comments before `retry_after`, and the job fails in the round that follows
- **THEN** the job ran in that round, its count is 1, and its entry has no `retry_after`

#### Scenario: A webhook round before the time
- **WHEN** a round of a `labeled` delivery comes before `retry_after`
- **THEN** the job does not run, and its entry does not change

#### Scenario: A lane that reads no change
- **WHEN** a row of `NO_MODEL_ROWS` or `MODEL_ROWS` is suspended, and polls come each 10 minutes
- **THEN** the row runs no round before its `retry_after`, runs one probe round at that time, and not each hour
