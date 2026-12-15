## ADDED Requirements

### Requirement: defect-verdict-fails-merge
The merge check SHALL fail when the latest review record on the head commit holds a defect verdict.

#### Scenario: open defect on the head
- **WHEN** the review records of the head commit hold a record with the verdict `defects` and no record on that head has a later last-write time
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect` that names the head commit, and `is_ready` is False

### Requirement: later-record-clears-defect
A later review record on the same head commit SHALL clear the defect verdict.

#### Scenario: clean record written after the defect record
- **WHEN** a record on the head commit with the verdict `clean` holds a later last-write time than the record with the verdict `defects`
- **THEN** `assess_merge_readiness` returns no blocker of kind `defect` and its defect state reads `clear`

### Requirement: older-head-does-not-clear
A record on an older head commit SHALL NOT clear a defect verdict on the head commit.

#### Scenario: clean record on an older head
- **WHEN** the head commit holds a record with the verdict `defects` and an older head commit holds a record with the verdict `clean` and a later last-write time
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect` and its defect state reads `open`

### Requirement: equal-time-fails-closed
The merge check SHALL fail closed when a defect record and a clean record on the head commit hold the same last-write time.

#### Scenario: equal last-write time
- **WHEN** a record with the verdict `defects` and a record with the verdict `clean` on the head commit hold the same last-write time
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect` and its defect state reads `open`

### Requirement: edited-record-decides
The merge check SHALL order the records on the head commit by their last-write time.

#### Scenario: a defect record edited after a clean record
- **WHEN** author A records `defects`, author B records `clean`, and author A then edits its record on the same head with no change of verdict
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect`, because the edited record holds the latest `updated_at`

### Requirement: defect-state-line
The merge check SHALL print the defect state on its own line.

#### Scenario: print the defect state
- **WHEN** `devops pr check-readiness 42` prints its result
- **THEN** its output holds exactly one line that starts with `Defect:`, and that line gives `open` or `clear`

### Requirement: unread-records-fail-closed
The merge check SHALL fail when it cannot read the review records of the head commit.

#### Scenario: unread comment list
- **WHEN** the read of the review records raises an error
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect_unread` that names the read error, the run exits 1, and the output holds no line that starts with `Defect:`
