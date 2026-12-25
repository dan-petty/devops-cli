## ADDED Requirements

### Requirement: The record of the failures in a row holds the times and the runner digest
The field `consecutive` of `roadmap:v1:failures:<owner>/<name>` SHALL hold the class, the count, the time of the last failure, the time when a hold of the implement lane began and the digest of the runner image of the Job that failed. The record SHALL stay one key and one write. A value that holds only the class and the count SHALL read as a record with no time and no digest.

#### Scenario: A round trip
- **WHEN** a record with the class `job_start_failed`, count 3, both times and a digest is written and read
- **THEN** the read gives the same five values

#### Scenario: A record of an earlier release
- **WHEN** the value of the field is `{"class": "types", "count": 2}`
- **THEN** the read gives the class `types` and count 2 with no time and no digest, and the lane is not held

### Requirement: Three Jobs in a row that fail at their start begin a hold
The third Job in a row of the class `job_start_failed` in one repository SHALL begin the hold of its implement lane, at the time of that failure. A later failure with 0 tokens SHALL keep the start time of the hold, whatever its class, and SHALL move the time of the last failure and the digest to its Job. A failure with more than 0 tokens and a delivery SHALL each end the hold.

#### Scenario: The third failure
- **WHEN** a round reports the third Job in a row of the class `job_start_failed`
- **THEN** the lane is held since the time of that failure, and after the second Job it is not held

#### Scenario: A failure of another class with no token
- **WHEN** the lane is held and a Job fails with the class `oom` and 0 tokens
- **THEN** the hold keeps its start time, and the record holds the time and the digest of that Job

#### Scenario: Two failures and then another class
- **WHEN** 2 Jobs fail with the class `job_start_failed` and the next Job fails with the class `types`
- **THEN** the record holds `types` with count 1, and the lane is not held

#### Scenario: A failure with tokens
- **WHEN** the lane is held and a Job fails with 40 tokens
- **THEN** the lane is not held

#### Scenario: A delivery
- **WHEN** the lane is held and a Job delivers its item
- **THEN** the record is gone and the lane is not held

### Requirement: A gauge holds the start time of the hold
Each implement round of a held lane SHALL send the gauge `devops_cli_service_implement_hold_start_timestamp_seconds` with the start time of the hold in Unix seconds and the labels `repo` and `class`, where `class` is `job_start_failed`. A round of a lane that is not held SHALL send no series of the gauge, because a sweep pod has a limit of 150 OTLP series.

#### Scenario: A held lane
- **WHEN** a round runs for a repository whose lane is held since 2026-12-14T02:00:00Z
- **THEN** the OTLP export holds the gauge at 1797213600 with that `repo` and the `class` `job_start_failed`

#### Scenario: A lane that is not held
- **WHEN** a round runs for a repository with no hold, and the lane of another repository is held
- **THEN** the OTLP export holds no series of the gauge

## MODIFIED Requirements

### Requirement: Implement job outcome counter
The roadmap Service SHALL increment `devops_cli_service_implement_jobs_total` with the labels `repo`, `item_class` and `result` once for each reported Job, except a left-out Job that counts no attempt. The `result` SHALL be the state of the Job (`succeeded`, `failed` or `gone`) when the report finds no failure class. When it finds one, the `result` SHALL be `evicted` for a pod that the kubelet evicted, `stopped` for a Job that ended Complete with a stop of its runner, and `failed` otherwise.

#### Scenario: A reported runner Job counts once
- **WHEN** A round reports a runner Job for repository `owner/repo` and item class `feat` that ended Complete with the result `drafted`.
- **THEN** The series `devops_cli_service_implement_jobs_total{repo="owner/repo",item_class="feat",result="succeeded"}` increases by one.

#### Scenario: A stop that the runner wrote before it exited 0
- **WHEN** A round of `example/app` reports a runner Job that ended Complete, and its item holds the stop with the class `parser`.
- **THEN** The series with `result` `stopped` increases by one, the series with `result` `failed` or `succeeded` does not change, the failures counter for `parser` and `example/app` increases by one, and a second round adds nothing.

#### Scenario: An evicted pod
- **WHEN** A round of `example/app` reports a runner Job whose pod the kubelet evicted.
- **THEN** The series with `result` `evicted` increases by one, the series with `result` `failed` does not change, and the failures counter counts the class once.

#### Scenario: An unschedulable pod
- **WHEN** The Service ended a Workflow whose pod stayed unschedulable for more than 10 minutes, and a round reports it.
- **THEN** The item records the failure class `unschedulable`, not `timeout`.

#### Scenario: A left-out Job that counts no attempt
- **WHEN** A round reports a first Job with the result `skipped` for an item.
- **THEN** No series of the counter changes.

#### Scenario: A Job that failed at its start
- **WHEN** A round of `example/app` reports a Job of the class `job_start_failed`, which counts no attempt of its item.
- **THEN** The series with `result` `failed` increases by one.
