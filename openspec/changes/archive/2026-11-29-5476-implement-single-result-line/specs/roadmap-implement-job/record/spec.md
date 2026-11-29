## ADDED Requirements

### Requirement: A reported Job writes no second line
The implement report MUST write no result line for an item whose live record already holds `implement.job_state`.

#### Scenario: Two reports of one ended Job
- **WHEN** a test calls `_report` twice for the same ended runner Job and the same GitHub record
- **THEN** the test observes one `roadmap job result:` line for the Job, and the second call writes no line

### Requirement: The record write precedes the result line
The implement report SHALL write `implement.job_state` to the GitHub record before it emits the `roadmap job result:` line.

#### Scenario: Order of the record write and the result line
- **WHEN** a test runs `_report` for an ended Job with a store recording the moment `implement.job_state` is written
- **THEN** no `roadmap job result:` line has been logged when `implement.job_state` is written, and one line is present when `_report` returns

### Requirement: A stopped Job with no spend writes zero
The implement result line of a stopped Job with no `implement.spend` MUST hold `tokens=0` and the recorded failure class.

#### Scenario: A stopped Job with no spend
- **WHEN** a test reports an ended Job with `result=stopped`, a failure class and no `implement.spend`
- **THEN** the result line holds `result=stopped`, the failure class and `tokens=0`
