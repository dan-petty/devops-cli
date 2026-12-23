## MODIFIED Requirements

### Requirement: A scoped update writes no last success
A scoped intake pass of a `roadmap-intake` unit SHALL write no job's last success to `schedule.json`.

#### Scenario: Scoped intake after an earlier intake round
- **WHEN** intake's last success is half an hour old and `run_intake_step` runs with `item_number` for one issue
- **THEN** `schedule.json` holds the same last success for intake as before

### Requirement: The requests of a scoped update name its job row
`run_intake_step` SHALL run in the request scope of the row `intake`. Each model request and GitHub request of the pass SHALL carry that job as its `row` label.

#### Scenario: A scoped intake sends a model request
- **WHEN** `run_intake_step` runs a scoped pass for issue 1, and the model answers through `LLMClient`
- **THEN** the points of `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total` carry `row` `intake`, and none carries `other`

### Requirement: A webhook key makes only the rows that declare it due
A row SHALL be due by a key only when its `batch_keys` hold that key. `refine` SHALL declare the `issues` keys `edited`, `labeled` and `unlabeled` and the comment key `reply`. `stage` SHALL declare `labeled`, `unlabeled`, `closed` and the `pull_request` key `closed`, and `implement` the same keys and the comment key `retry`. `alternatives` SHALL declare the internal key `urgent_placed` and no webhook key, and `refine` the internal key `urgent_checked`.

#### Scenario: A labeled delivery
- **WHEN** every row is fresh by its interval and a signed `issues` `labeled` delivery arrives
- **THEN** `refine`, `stage`, `implement` and `inherit` are due, and `intake`, `retitle` and `alternatives` are not

#### Scenario: A closed plan pull request makes the stage and implement rows due
- **WHEN** every row of the due table is fresh by its interval and the batch holds the key `("webhook", "pull_request", "closed")`
- **THEN** the `stage`, `implement` and `cleanup` rows are due, and each other row of the due table is not due

#### Scenario: The keys of the other rows
- **WHEN** a test reads the `batch_keys` of the rows
- **THEN** `retitle` declares `edited`, `inherit` declares `labeled` and `unlabeled`, `cleanup` declares the two `closed` keys, and `release_comments` declares the `release` key `published`

#### Scenario: An opened delivery
- **WHEN** every row is fresh by its interval and a signed `issues` `opened` delivery arrives
- **THEN** neither `refine` nor `alternatives` is due

#### Scenario: The key of an urgent check
- **WHEN** every row is fresh by its interval and the batch holds the key `("internal", "roadmap", "urgent_checked")`
- **THEN** `refine` is due, and each other row of the due table is not due

### Requirement: An issue comment delivery runs the row that its text wakes
A trusted `issue_comment` delivery SHALL make one row due in the sweep that it creates: the row `implement` when the comment body is the retry command, and the row `refine` otherwise. A delivery that the comment rule refuses SHALL create no sweep. The delivery SHALL write no due mark.

#### Scenario: A retry comment clears the stop and submits a Job
- **WHEN** a signed trusted `implement: retry` comment arrives for a Blocked issue that holds a Service stop, each row is fresh by its interval, and its sweep runs
- **THEN** the sweep runs the row `implement` and no other row, and the retry rule of that row clears the stop, so the row can submit a runner Job

#### Scenario: A trusted reply runs the refine row
- **WHEN** a signed trusted comment that is not the retry command arrives, each row is fresh by its interval, and its sweep runs
- **THEN** the sweep runs the row `refine` and no other row

#### Scenario: An author with no write access
- **WHEN** a signed `implement: retry` comment has the author association `NONE`
- **THEN** the consumer refuses the delivery, and no Workflow exists

## ADDED Requirements

### Requirement: An issues delivery creates the intake unit, and another event creates a sweep
The roadmap consumer SHALL create the `roadmap-intake` Workflow of an `issues` `opened`, `edited` or `reopened` delivery that names an issue, and SHALL create no sweep for it. For each other subscribed event of a repository in `service.repos`, it SHALL create a sweep or join a sweep that has no start time, as `roadmap-sweep` gives it. A delivery of the App's own bot SHALL create nothing.

#### Scenario: A subscribed issues delivery creates the intake unit
- **WHEN** a signed delivery of `issues` `opened`, `edited` or `reopened` with an issue number arrives, and no hold is active
- **THEN** the Service creates one `roadmap-intake` Workflow for that issue, and no `roadmap-sweep` Workflow

#### Scenario: A pull request delivery creates a sweep
- **WHEN** a signed delivery of `pull_request` `synchronize` names pull request 42, and no sweep of the repository waits
- **THEN** the Service creates one `roadmap-sweep` Workflow for the repository

#### Scenario: A delivery of the App's own bot starts nothing
- **WHEN** a signed `pull_request` delivery carries the login of the App's bot as its sender
- **THEN** the consumer refuses the delivery and creates no Workflow

## REMOVED Requirements

### Requirement: An event with no scoped update stays a hint
**Reason**: `run_scoped_update` is gone (#11132).
**Migration**: An event that no row declares creates a sweep with no event (`roadmap-sweep`).

### Requirement: A pull request, review or check suite delivery runs the watch row scoped to its pull requests
**Reason**: `run_scoped_update` is gone, and it had no caller (#11132).
**Migration**: The delivery creates a sweep, which runs the row `watch` at its interval of 3 minutes.

### Requirement: A closed plan pull request wakes the lanes of its rows
**Reason**: The Service runs no lanes (#10978).
**Migration**: The sweep of the event `pull_request.closed` runs the rows `stage`, `implement` and `cleanup`.

### Requirement: Scoped wake filter
**Reason**: `lanes_to_wake` is gone, and the Service runs no lanes (#10978).
**Migration**: The requirement `A webhook key makes only the rows that declare it due`.

### Requirement: A subscribed event runs its scoped update on the lane of its row, and an issues delivery creates the intake unit
**Reason**: `run_scoped_update` is gone, and the Service runs no lanes (#11132).
**Migration**: The requirement `An issues delivery creates the intake unit, and another event creates a sweep`.

### Requirement: A reported urgent placement wakes the alternatives lane after the settle time
**Reason**: No scoped update exists that can report a placement, and nothing called the timer after #10978. This change deletes the timer.
**Migration**: The row `alternatives` takes a new urgent item at its own interval. #11132 stays open for the wake.
