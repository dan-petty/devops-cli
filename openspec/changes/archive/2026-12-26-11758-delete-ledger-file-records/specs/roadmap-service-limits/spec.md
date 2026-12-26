## RENAMED Requirements

- FROM: `### Requirement: A new input and an old record keep the digest rule`
- TO: `### Requirement: A new input and an entry with no retry time keep the digest rule`

## MODIFIED Requirements

### Requirement: The ledger keeps the causes of a job
The entry of a job in `valkey-roadmap` SHALL hold the cause of each failed round, so a new pod reads them. A failed round with no recorded cause SHALL read as `unknown`. With no `roadmap.state.url`, the ledger SHALL keep its entries in the memory of the process only. The ledger MUST NOT write a file.

#### Scenario: A restart keeps the causes
- **WHEN** a ledger records the causes `provider` and `plan_defect` in the store, and a new process makes a ledger over the same store
- **THEN** the new ledger holds those two causes in that order

#### Scenario: An entry with no causes
- **WHEN** the store holds an entry of a job at the limit, with no causes
- **THEN** the job is suspended, and its causes read as `unknown`

### Requirement: A restart keeps what stops the Service
The halt, the GitHub requests of the last hour and the ledger of failed rounds SHALL be in `valkey-roadmap`, so a new pod reads them. A pod SHALL write each request to its window before it sends the request. A run that starts during a halt SHALL start no round.

#### Scenario: A pod stops in the middle of a round
- **WHEN** a pod sends 3 requests of a round and stops before the round ends
- **THEN** the window of the next pod holds 3 requests

#### Scenario: A halt and a failed job
- **WHEN** one pod writes the halt, a job fails its limit of rounds, and a new pod starts
- **THEN** the new pod starts no round, and after a person clears the halt, the next round does not run the job

### Requirement: The Service shows each suspended job
`devops_cli_service_job_suspended` SHALL be 1, with the labels `repo`, `row` and `class`, while a job has failed its limit of rounds in a row, and 0 after it fails on new input or succeeds. The label `class` SHALL be the class of the last cause of the job, or `unknown` when that cause is no failure class. When the class of a job changes, or its entry clears, the series of the old class SHALL read 0. A new pod that reads a suspended entry with a `retry_after` SHALL send its gauge.

#### Scenario: A job that fails its limit of rounds
- **WHEN** a ledger with a limit of 2 counts failures of one job on input a, a, b and b, then a success
- **THEN** the job's gauge reads 0, 1, 0, 1, then 0

#### Scenario: A class that changes
- **WHEN** a job fails twice with the class `provider` and a third time with the class `parser` on one input
- **THEN** the series with `class="parser"` reads 1 and the series with `class="provider"` reads 0

#### Scenario: A new pod over the same store
- **WHEN** a job failed its limit of rounds in one pod, and a round of a new pod reads its entry
- **THEN** the round does not run the job, and the job's gauge reads 1

#### Scenario: A cause that is no failure class
- **WHEN** a new pod reads an entry at the limit whose cause is the name `GitHubOperationError`
- **THEN** the gauge of the job reads 1 with `class="unknown"`

### Requirement: A new input and an entry with no retry time keep the digest rule
A new input SHALL run a suspended job at once, before its `retry_after`, and a failure on a new input SHALL restart the count at 1 with no `retry_after`. A poll or a webhook alone SHALL bring no new input to any row. An entry at the limit with no `retry_after` SHALL keep the digest rule: the job stays suspended on the same input at any later time.

#### Scenario: A new input before the time
- **WHEN** a person comments before `retry_after`, and the job fails in the round that follows
- **THEN** the job ran in that round, its count is 1, and its entry has no `retry_after`

#### Scenario: A webhook round before the time
- **WHEN** a round of a `labeled` delivery comes before `retry_after`
- **THEN** the job does not run, and its entry does not change

#### Scenario: A lane that reads no change
- **WHEN** a row of `NO_MODEL_ROWS` or `MODEL_ROWS` is suspended, and polls come each 10 minutes
- **THEN** the row runs no round before its `retry_after`, runs one probe round at that time, and not each hour

#### Scenario: An entry with no retry time
- **WHEN** the store holds an entry at the limit with no `retry_after`, and a poll comes 30 days later on the same input
- **THEN** the job is suspended, and it runs on a new input

## REMOVED Requirements

### Requirement: The Service shows each state record that it could not write
**Reason**: The Service writes no state record: the halt, the windows and the ledger are in `valkey-roadmap`, and only tests wrote the file of the ledger (#11758).
**Migration**: The requirement "Coordination-key store for failure and consecutive-failure ledgers" of `roadmap-state/records` holds the rule for a write that fails: the run ends with exit status 75.
