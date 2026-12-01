## MODIFIED Requirements

### Requirement: The job writes how its run ended
`publish` SHALL write `implement.result` as the last mark of the write that ends each run of an item: `drafted` at the draft pull request, `stopped` for a stop, `yielded` for a claim, `returned` for a return to New, and `skipped` for a left-out item. `prepare` SHALL clear the key. A later `publish` of a run that ran its steps SHALL write nothing and give the result.

#### Scenario: A run that a claim ended
- **WHEN** a person claims the item while group 1 runs
- **THEN** the record holds `implement.result` equal to `yielded`

#### Scenario: A run that stops
- **WHEN** the scoped checks stop the item
- **THEN** the record holds `implement.result` equal to `stopped`, written after `implement.stopped`

#### Scenario: A stale result
- **WHEN** a new Job starts on an item whose record holds `implement.result` equal to `drafted`, and the Job is killed in its first group
- **THEN** the record holds no `implement.result`

#### Scenario: A second publish of a stopped run
- **WHEN** `publish` of a Planned item opened the draft and stopped, and `publish` runs again on the same run folder
- **THEN** the second `publish` gives `stopped`, pushes nothing, opens no draft and posts no comment

#### Scenario: A Job of the Service that left its item out
- **WHEN** `prepare` left the item out, and the record names a Job that no round reported and holds no `implement.result`
- **THEN** `publish` records `implement.result` equal to `skipped` and posts no comment

#### Scenario: A left-out run that the record does not name
- **WHEN** `prepare` left the item out, and the record names no unreported Job or holds a result
- **THEN** `publish` changes nothing in the record
