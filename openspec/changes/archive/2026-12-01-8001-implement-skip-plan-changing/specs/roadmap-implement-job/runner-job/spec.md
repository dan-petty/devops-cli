## ADDED Requirements

### Requirement: The round judges an item again before it creates its Job
Right before it creates a Job, the round SHALL judge the item again, from a fresh read, with the rules of the selection. For an item that this judge leaves out, it SHALL create no Job, record no Job on the item, and log one line that names the item.

#### Scenario: The plan is ready after the walk of the round
- **WHEN** the draft of a selected item is marked ready for review after the plan of the round and before the create
- **THEN** the round creates no Job, the record holds no `implement.job`, and the log names the item

#### Scenario: A stage Job takes the item after the walk of the round
- **WHEN** a stage Job checks a selected item out after the plan of the round and before the create
- **THEN** the round creates no Job and the item holds no `owner/service`

### Requirement: A Job that left its item out counts no attempt
For a Job with the result `skipped`, while the item had fewer than 3 such Jobs in a row, the report SHALL write no stop, no comment, no attempt count and no result line, and SHALL keep `implement.continuations`. It SHALL set an unclaimed item In Progress back to Planned or Ready and count the Job in `implement.skips`.

#### Scenario: A Staged item
- **WHEN** a round reports a Job with the result `skipped` for a Staged item that is In Progress
- **THEN** the item is Ready with no `implement.stopped`, `implement.job_state` is `succeeded`, `implement.skips` is `1`, and no counter changes

#### Scenario: A Planned item
- **WHEN** the plan of that item is on the default branch at the report
- **THEN** the item is Planned

#### Scenario: The selection takes the item again
- **WHEN** the selection still takes the item after the report
- **THEN** the round creates a Job for it

#### Scenario: A claimed item
- **WHEN** a person holds the item at the report
- **THEN** the Status and the claim of the person stay, and the item records no stop

### Requirement: A fourth Job in a row that leaves an item out stops it
After 3 Jobs in a row with the result `skipped`, the report of the next one SHALL count an attempt with the result `stopped` and SHALL stop the item as for a Job with no result. The report of a Job with another end SHALL remove `implement.skips`.

#### Scenario: Four left-out Jobs in a row
- **WHEN** the report finds the fourth Job in a row with the result `skipped`
- **THEN** the item is Blocked, `implement.stopped` is `job`, and the failure counter increases by one

#### Scenario: Another end
- **WHEN** a Job with the result `drafted` follows a left-out Job
- **THEN** the record holds no `implement.skips`

## MODIFIED Requirements

### Requirement: A Job that leaves its item eligible stops the item
When a reported Job leaves its item neither In Review nor stopped, and its result is not `drafted`, `yielded` or `returned`, the round SHALL set the item Blocked and record `implement.stopped` as `job`, except for a left-out Job that counts no attempt. No Job SHALL be created for the item before a clear rule runs.

#### Scenario: A Job that failed
- **WHEN** the Job of an item has the condition Failed, the item is In Progress, the record holds no `implement.result`, and no continuation applies to it
- **THEN** the item gets a comment with the state `failed` and the tail of the log
- **AND** `implement.job_state` is `failed`, the Status is Blocked, and `implement.stopped` is `job`
- **AND** the next round creates no Job for the item

### Requirement: The report reads the result of a Job
The round SHALL read `implement.result` when it reports a Job that ended. A Job with the result `drafted`, `yielded` or `returned` SHALL cause no stop of the item, and `skipped` follows the rules for a left-out Job. A Job with no result SHALL get its stop and its class from the Status of the item and the tail of its log, with `classify_failure`.

#### Scenario: A yielded Job
- **WHEN** the Job of an item ended, the item is In Progress, and the record holds `implement.result` equal to `yielded`
- **THEN** the round records `implement.job_state`, sets no Status, and records no `implement.stopped`

#### Scenario: A Job with no result
- **WHEN** the Job of an item failed, the item is In Progress, the record holds no result, and the log holds an out-of-memory line
- **THEN** the round records the class `oom` and sets the item Blocked
