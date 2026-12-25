## ADDED Requirements

### Requirement: The create path refuses a Job while the lane is held
The create path of the implement round SHALL create no Job for an item of a repository whose implement lane is held, and SHALL NOT write the record of that item. The refusal SHALL come before the claim of the item and SHALL raise `RoadmapImplementHeldError`. The round SHALL log one line with the repository, the cause, the count and the start time, and SHALL stop its create loop. A round of another repository SHALL create its Job.

#### Scenario: Three stops in a row in one repository
- **WHEN** the consecutive record of a repository holds 3 stops in a row of the class `job_start_failed`, the lane is held, and an item of that repository is due
- **THEN** the round creates no Job for that repository and `create_workflow` is called no time
- **AND** no key of the item is written, and the item keeps its Status

#### Scenario: Another repository with no hold
- **WHEN** one repository holds the hold and a due item of another repository is in the round of that other repository
- **THEN** the round of the other repository creates the Job of its item

#### Scenario: The hold ends before the create
- **WHEN** the record of a repository holds no `hold_since` and an item of that repository is due
- **THEN** the round creates the Job as before

#### Scenario: The refusal is no refusal of the Kubernetes API
- **WHEN** the create path raises the refusal of a held lane
- **THEN** the error is a `RoadmapImplementHeldError` and not a `ClusterJobRefusedError`, so the alert `RoadmapServiceJobCreateRefused` does not fire

### Requirement: One test Job runs on a new image or after 1 hour
While the lane of a repository is held, the create path SHALL allow one Job when the digest of the runner image of CronJob `devops-cli-runner` differs from the digest in the record, or when 1 hour has passed since the last stop in the record. The create path SHALL refuse the Job otherwise. A model call of the test Job SHALL end the hold. A further stop before a model call SHALL keep the hold and restart the hour, also when the class of that stop is another class.

#### Scenario: A new runner image
- **WHEN** the record holds a hold with the digest of the old runner image and the CronJob names another digest
- **THEN** `hold_refuses` gives False and one Job is created
- **AND** while that Job runs, no second Job of the repository starts

#### Scenario: 1 hour after the last stop
- **WHEN** the record holds a hold whose time of the last stop is 2 hours before the create, and the digest is unchanged
- **THEN** `hold_refuses` gives False and one Job is created

#### Scenario: A model call of the test Job
- **WHEN** the test Job makes a model call and its report counts more than 0 tokens
- **THEN** the record holds no `hold_since` and the lane is not held

#### Scenario: A test Job that stops again before a model call
- **WHEN** the test Job stops before its first model call with the line `✗ UNEXPECTED_ERROR: any text`
- **THEN** the record keeps the `hold_since`, moves the time to the stop of the test Job, and the lane stays held

#### Scenario: A test Job that stops with another class before a model call
- **WHEN** the test Job stops before its first model call with another class, such as `oom`, and spent 0 tokens
- **THEN** the record keeps the `hold_since`, moves the time and the digest to the stop of the test Job, and the lane stays held

#### Scenario: Less than 1 hour and the same image
- **WHEN** the record holds a hold with the digest of the runner image and the time of the last stop is 20 minutes before the create
- **THEN** `hold_refuses` gives True and the round creates no Job

#### Scenario: A digest that the lane does not know
- **WHEN** the record holds a hold with an empty digest, or the CronJob names no digest
- **THEN** `hold_refuses` gives True, because the lane cannot show that the image changed

### Requirement: A Job created records the runner image digest
The create path SHALL read the digest of the runner image with `ClusterJobs.template_digest(RUNNER_TEMPLATE)` and SHALL write it into `implement.job_digest` in the write that claims the item. A `ClusterJobError` of that read SHALL raise before any write of the item, as for a missing CronJob.

#### Scenario: A Job created by the round
- **WHEN** the round creates the Job of an item
- **THEN** `implement.job_digest` holds the digest of the runner container of the CronJob, and the comment of the Job names that digest

## MODIFIED Requirements

### Requirement: A Job that leaves its item eligible stops the item
When a reported Job leaves its item neither In Review nor stopped, and its result is not `drafted` or `yielded`, the round SHALL set the item Blocked and record `implement.stopped` as `job`, except for a left-out Job that counts no attempt and except for a Job whose class is `job_start_failed`. No Job SHALL be created for the item before a clear rule runs.

#### Scenario: A Job that failed
- **WHEN** the Job of an item has the condition Failed, the item is In Progress, the record holds no `implement.result`, and no continuation applies to it
- **THEN** the item gets a comment with the state `failed` and the tail of the log
- **AND** `implement.job_state` is `failed`, the Status is Blocked, and `implement.stopped` is `job`
- **AND** the next round creates no Job for the item

#### Scenario: A Job that stopped before its first model call
- **WHEN** the Job of an item stopped before its first model call, the log holds the line `✗ UNEXPECTED_ERROR: any text`, and the Job spent no token
- **THEN** the class is `job_start_failed`, the item gets the comment of that class with no stop, and the Status is not Blocked
- **AND** `implement.stopped` is not set and the next round may create a Job for the item once the lane is not held

### Requirement: The report reads the result of a Job
The round SHALL read `implement.result` when it reports a Job that ended. A Job with the result `drafted` or `yielded` SHALL cause no stop of the item, and `skipped` follows the rules for a left-out Job. A Job with no result SHALL get its stop and its class from the Status of the item and the tail of its log, with `classify_failure`, on evidence that holds the result and the tokens of the Job. A Job of the class `job_start_failed` SHALL count no attempt.

#### Scenario: A yielded Job
- **WHEN** the Job of an item ended, the item is In Progress, and the record holds `implement.result` equal to `yielded`
- **THEN** the round records `implement.job_state`, sets no Status, and records no `implement.stopped`

#### Scenario: A Job with no result
- **WHEN** the Job of an item failed, the item is In Progress, the record holds no result, and the log holds an out-of-memory line
- **THEN** the round records the class `oom` and sets the item Blocked

#### Scenario: A Job with no result and no token
- **WHEN** the Job of an item failed before its first model call, the record holds no result, and the log ends with the line `✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated`
- **THEN** the evidence passed to `classify_failure` holds an empty result and 0 tokens
- **AND** the class is `job_start_failed` and the item is not Blocked

#### Scenario: A Job that spent tokens and failed at a check
- **WHEN** the Job of an item spent more than 0 tokens and its log holds a real mypy error line
- **THEN** the evidence passed to `classify_failure` holds the tokens of the Job and no empty count
- **AND** the class is `types` and the item is stopped as before
