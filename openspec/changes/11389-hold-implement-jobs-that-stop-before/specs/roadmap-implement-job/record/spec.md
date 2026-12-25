## ADDED Requirements

### Requirement: The consecutive record holds the times and the runner digest
The consecutive failure record of field `consecutive` of `roadmap:v1:failures:<owner>/<name>` SHALL hold the class, the count, the time of the last stop of that class in a row, the time a hold of the implement lane began and the digest of the runner image of the Job that stopped. The record SHALL stay one key and one write, and a read of a value that holds only the class and the count SHALL give a record with no time and no digest.

#### Scenario: The hold begins at the third stop
- **WHEN** the implement row reports 3 stops of the class `job_start_failed` in a row in one repository
- **THEN** the record holds count 3, the time of the third stop, and a `hold_since` equal to the time of the third stop
- **AND** a stop of the same class that follows keeps the `hold_since` and moves the time and the digest

#### Scenario: A record of an earlier release
- **WHEN** the value of the key holds `{"class": "types", "count": 2}` and no time
- **THEN** the read gives the class `types`, count 2, no time and no digest, and no hold is active

### Requirement: A hold ends only after a model call
A stop of a Job that spent 0 tokens SHALL keep an existing `hold_since`, also when the class of the stop is another class. A stop of a Job that spent more than 0 tokens SHALL clear `hold_since`. A delivery SHALL clear the record.

#### Scenario: The hold ends
- **WHEN** the record of a hold is cleared by a Job that delivered, or replaced by a stop of a Job that spent more than 0 tokens
- **THEN** the record holds no `hold_since`

#### Scenario: A stop of another class before a model call keeps the hold
- **WHEN** the record holds a `hold_since` and a round reports a stop of another class for a Job that spent 0 tokens
- **THEN** the record keeps the `hold_since` and moves the time and the digest to that Job

### Requirement: The hold gauge names the start time
The implement row SHALL send the gauge `devops_cli_service_implement_hold_seconds` with the labels `repo` and `class` at the start time of an active hold in Unix seconds, and the value 0 when the lane of the repository is not held. The gauge SHALL be sent when the record is written and when a record is read at the start of the round, so that a hold that ends is sent with the value 0.

#### Scenario: A held lane
- **WHEN** the record of a repository holds a `hold_since` of 2026-12-14T02:00:00Z for the class `job_start_failed`
- **THEN** `devops_cli_service_implement_hold_seconds` is observed with `repo` equal to that repository, `class` equal to `job_start_failed`, and the value of that time in Unix seconds

#### Scenario: A lane that is not held
- **WHEN** the record holds no `hold_since`
- **THEN** `devops_cli_service_implement_hold_seconds` is observed with the value 0 for the class `job_start_failed`
