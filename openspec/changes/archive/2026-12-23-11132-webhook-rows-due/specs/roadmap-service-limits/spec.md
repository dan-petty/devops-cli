## MODIFIED Requirements

### Requirement: A round reads comments only for a job that failed
A round SHALL read the comments only when a job that may run in it holds a failed round. A round that a webhook started SHALL read them as a poll does, so the input of a job is the same in both. A round with no failed job and a dry run SHALL read no comment. A read that fails SHALL count as no failed round of a job.

#### Scenario: No failed job
- **WHEN** no job of the lane has failed a round, and a poll follows
- **THEN** the round does not read the comments

#### Scenario: A round that a webhook started
- **WHEN** a job has failed its limit of rounds, a person comments, and webhook rounds and polls follow in turn while the job still fails
- **THEN** the job runs for its limit of rounds and then does not run

#### Scenario: A dry run
- **WHEN** a job has failed its limit of rounds and a round runs with `dry_run`
- **THEN** the round does not read the comments

### Requirement: The suspension line names the new inputs
The log line that suspends a job SHALL name the failure class of the rounds and the time of the next probe round, and SHALL say that a change of an issue that the job reads or a comment of a person runs the job at once.

#### Scenario: The line names the comment
- **WHEN** a job fails its limit of rounds with the class `provider`
- **THEN** the log line that suspends the job contains `provider`, the time one hour after the last failed round, and `a comment of a person`

### Requirement: A new input and an old record keep the digest rule
A new input SHALL run a suspended job at once, before its `retry_after`, and a failure on a new input SHALL restart the count at 1 with no `retry_after`. A poll or a webhook alone SHALL bring no new input to any row. A ledger entry of four or five fields, written before `retry_after`, SHALL load with no `retry_after` and keep the digest rule: the job stays suspended on the same input at any later time. A ledger file that cannot be read SHALL still stop the start with an error that names it.

#### Scenario: A new input before the time
- **WHEN** a person comments before `retry_after`, and the job fails in the round that follows
- **THEN** the job ran in that round, its count is 1, and its entry has no `retry_after`

#### Scenario: A webhook round before the time
- **WHEN** a round of a `labeled` delivery comes before `retry_after`
- **THEN** the job does not run, and its entry does not change

#### Scenario: A lane that reads no change
- **WHEN** a row of `NO_MODEL_ROWS` or `MODEL_ROWS` is suspended, and polls come each 10 minutes
- **THEN** the row runs no round before its `retry_after`, runs one probe round at that time, and not each hour

#### Scenario: A record of five fields
- **WHEN** the ledger file holds an entry of 5 fields at the limit, and a poll comes 30 days later on the same input
- **THEN** the file loads, the job is suspended, and it runs on a new input

#### Scenario: A record that cannot be read
- **WHEN** the ledger file holds text that is not a record, or an entry whose `retry_after` is no time
- **THEN** the start fails with an error that names the file
