## MODIFIED Requirements

### Requirement: A new input and an old record keep the digest rule
A new input SHALL run a suspended job at once, before its `retry_after`, and a failure on a new input SHALL restart the count at 1 with no `retry_after`. A poll alone SHALL bring no new input to any row. A ledger entry of four or five fields, written before `retry_after`, SHALL load with no `retry_after` and keep the digest rule: the job stays suspended on the same input at any later time. A ledger file that cannot be read SHALL still stop the start with an error that names it.

#### Scenario: A new input before the time
- **WHEN** a webhook round comes before `retry_after`, and the job fails in it
- **THEN** the job ran in that round, its count is 1, and its entry has no `retry_after`

#### Scenario: A lane that reads no change
- **WHEN** a row of `NO_MODEL_ROWS` or `MODEL_ROWS` is suspended, and polls come each 10 minutes
- **THEN** the row runs no round before its `retry_after`, runs one probe round at that time, and not each hour

#### Scenario: A record of five fields
- **WHEN** the ledger file holds an entry of 5 fields at the limit, and a poll comes 30 days later on the same input
- **THEN** the file loads, the job is suspended, and it runs on a new input

#### Scenario: A record that cannot be read
- **WHEN** the ledger file holds text that is not a record, or an entry whose `retry_after` is no time
- **THEN** the start fails with an error that names the file
