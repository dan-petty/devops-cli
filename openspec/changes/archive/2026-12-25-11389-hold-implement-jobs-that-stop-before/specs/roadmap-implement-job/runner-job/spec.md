## ADDED Requirements

### Requirement: A held lane has a limit of no Job or of one test Job
While the implement lane of a repository is held, the limit of its running implement Jobs SHALL be 0 in place of `roadmap.implement.max_parallel_jobs`. The limit SHALL be 1 when the digest of the runner image of CronJob `devops-cli-runner` differs from the digest in the record of the failures in a row, or 1 hour after the last failure. A digest that is not known SHALL show no new image. The limit SHALL count each running Job, also one that started before the hold.

#### Scenario: The fourth Job
- **WHEN** 3 Jobs of a repository failed in a row with the class `job_start_failed`, the runner image did not change, and an item is due less than 1 hour later
- **THEN** the round creates no Job, and the record and the Status of the item do not change

#### Scenario: Two due items and one test Job
- **WHEN** the lane is held, the runner image is new or the last failure is 2 hours old, `roadmap.implement.max_parallel_jobs` is 2, and two items with disjoint change sets are due
- **THEN** the round creates exactly one Job

#### Scenario: A round while the test Job runs
- **WHEN** the lane is held, a test Job runs, `roadmap.implement.max_parallel_jobs` is 2, and a second item with a disjoint change set is due
- **THEN** the round creates no second Job

#### Scenario: A test Job that fails at its start again
- **WHEN** the test Job of a new runner image fails with 0 tokens
- **THEN** the lane stays held with the same start time, and the next round creates no Job

#### Scenario: A test Job that recorded tokens
- **WHEN** a test Job recorded 40 tokens and then failed at a type check
- **THEN** the item is Blocked with the class `types`, and the lane is not held

#### Scenario: A runner digest that is not known
- **WHEN** the lane is held, the last failure is 20 minutes old, and CronJob `devops-cli-runner` does not exist
- **THEN** the round creates no Job

#### Scenario: Another repository
- **WHEN** the lane of one repository is held and an item of another repository is due
- **THEN** the round of the other repository creates the Job of its item

### Requirement: A round logs the hold
A round of a held lane whose limit is 0 SHALL log one INFO line with the repository, the start time of the hold and its cause.

#### Scenario: A held lane
- **WHEN** a round runs for `example/app`, whose lane is held since 2026-12-14T02:00:00Z
- **THEN** the log holds one line that names `example/app`, `2026-12-14T02:00:00Z` and `job_start_failed`

## MODIFIED Requirements

### Requirement: The Service submits implement Jobs for the disjoint items of one repository
`NO_MODEL_ROWS` SHALL run `implement` after `metrics` every seven minutes in the job clone. A round SHALL count active implement Workflows and legacy Jobs against `roadmap.implement.max_parallel_jobs`, plan Staged and Planned items for free slots, and create one Argo Workflow referencing `roadmap-implement` with `workflowTemplateRef` and `arguments` only. The Service SHALL run no step itself.

#### Scenario: A Staged low-effort P1 bug
- **WHEN** a round of the row runs on a Staged Ready P1 bug of low effort
- **THEN** the API receives one Workflow create referencing `roadmap-implement` and zero `batch/v1` Job creates, and a second round with the Workflow still running creates no second Workflow

#### Scenario: A running Job of another item
- **WHEN** an implement Workflow or Job of the repository has not ended and carries the item label of one item, a second Staged item is ready with a disjoint change set, and the setting is 2
- **THEN** the round creates one Workflow, for the second item

#### Scenario: The template is missing
- **WHEN** CronJob `devops-cli-runner` does not exist
- **THEN** the round still creates the implement Workflow referencing `roadmap-implement`, logs a warning, and records no `implement.job_digest`

#### Scenario: A Planned item
- **WHEN** the plan of a Ready P1 bug of low effort is on `origin/main` and its branch is gone
- **THEN** the round creates one Workflow referencing `roadmap-implement` with the parameters of that item

### Requirement: The Job is recorded before it is created
The round SHALL record the name of the Workflow in `implement.job` and the digest of the runner image of CronJob `devops-cli-runner` in `implement.job_digest`, and clear `implement.job_state`, before it creates the Workflow. A create that fails SHALL remove the record of the Workflow and release the service claim. So a Workflow that no record names does not exist, and an item whose Workflow dies early is reported and stopped.

#### Scenario: The order
- **WHEN** a round creates the Workflow for item 1
- **THEN** the record of item 1 holds the Workflow name when the API receives the create

#### Scenario: A refused create
- **WHEN** the API refuses the create
- **THEN** the round raises `ClusterJobError`, clears `implement.job`, and releases the service claim

#### Scenario: The digest of the runner image
- **WHEN** a round creates the Workflow for item 1 and CronJob `devops-cli-runner` names a digest
- **THEN** `implement.job_digest` of item 1 holds that digest

### Requirement: A Job that leaves its item eligible stops the item
When a reported Job leaves its item neither In Review nor stopped, and its result is not `drafted` or `yielded`, the round SHALL set the item Blocked and record `implement.stopped` as `job`, except for a left-out Job that counts no attempt and for a Job of the class `job_start_failed` with a continuation left. No Job SHALL be created for a stopped item before a clear rule runs.

#### Scenario: A Job that failed
- **WHEN** the Job of an item has the condition Failed with a class other than `job_start_failed`, the item is In Progress, the record holds no `implement.result`, and no continuation applies to it
- **THEN** the item gets a comment with the state `failed` and the tail of the log
- **AND** `implement.job_state` is `failed`, the Status is Blocked, and `implement.stopped` is `job`
- **AND** the next round creates no Job for the item

#### Scenario: A Job that failed at its start
- **WHEN** the Job of an In Progress item fails with the class `job_start_failed`, and `implement.continuations` is less than `roadmap.implement.continuations_per_item`
- **THEN** the item is not Blocked, `implement.stopped` is not set, and the next round takes the item again when the lane is not held

#### Scenario: A Job that failed at its start with no continuation left
- **WHEN** the Job of an item fails with the class `job_start_failed`, and `implement.continuations` is equal to `roadmap.implement.continuations_per_item`
- **THEN** the item is Blocked, `implement.stopped` is `job`, and the next Job of the lane takes another due item

### Requirement: The report reads the result of a Job
The round SHALL read `implement.result` when it reports a Job that ended. A Job with the result `drafted` or `yielded` SHALL cause no stop of the item, and `skipped` follows the rules for a left-out Job. A Job with no result SHALL get its stop and its class from the Status of the item and the tail of its log, with `classify_failure`, on evidence that holds the result and the new tokens of the Job.

#### Scenario: A yielded Job
- **WHEN** the Job of an item ended, the item is In Progress, and the record holds `implement.result` equal to `yielded`
- **THEN** the round records `implement.job_state`, sets no Status, and records no `implement.stopped`

#### Scenario: A Job with no result
- **WHEN** the Job of an item failed, the item is In Progress, the record holds no result, and the log holds an out-of-memory line
- **THEN** the round records the class `oom` and sets the item Blocked

#### Scenario: A Job with no result and no token
- **WHEN** the Job of an item failed, the record holds no result and no new token, and the log ends with the line `✗ UNEXPECTED_ERROR: any text`
- **THEN** the round reports the class `job_start_failed`

#### Scenario: A Job with tokens and no result
- **WHEN** the Job of an item failed, the record holds no result and 40 new tokens, and the log holds a real mypy error line
- **THEN** the round records the class `types` and sets the item Blocked
