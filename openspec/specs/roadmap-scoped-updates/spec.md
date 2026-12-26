# roadmap-scoped-updates Specification

## Purpose
The rows and the units that a subscribed webhook event of the roadmap starts, the scoped intake of one issue, and the record that keeps the reconciling poll from doing that intake again or from skipping a change that it did not handle.

## Requirements

### Requirement: A scoped intake pass writes no last success
A scoped intake pass of a `roadmap-intake` unit SHALL write no job's last success to `schedule.json`.

#### Scenario: Scoped intake after an earlier intake round
- **WHEN** intake's last success is half an hour old and `run_intake_step` runs with `item_number` for one issue
- **THEN** `schedule.json` holds the same last success for intake as before

### Requirement: The reconciling poll decides a lost delivery and not a handled one
After a scoped intake pass, the next poll SHALL run intake when another fresh candidate is open, also before intake's hourly interval. That intake SHALL decide the other candidate and SHALL not decide the issue of the scoped pass again.

#### Scenario: One delivered and one lost event
- **WHEN** the scoped intake pass of candidate 2 ran, the delivery of candidate 1 (`opened` or `reopened`) is lost, and a poll comes five minutes later, before intake's interval
- **THEN** the poll runs intake, the model judges candidate 1, and the model judged candidate 2 only once, in the scoped pass

### Requirement: A scoped intake pass keeps the record that a capped round left
A scoped intake pass SHALL add the issue that it decided to the intake record, SHALL keep every other entry, and SHALL keep intake due when the record was due.

#### Scenario: A scoped intake pass after a capped round
- **WHEN** a round decides five of seven candidates and leaves a fresh one, and a scoped intake pass runs for candidate 6
- **THEN** the record holds the entries of candidates 1 to 6 and stays due, and the next poll decides candidate 7 alone

### Requirement: The requests of a scoped intake pass name its job row
`run_intake_step` SHALL run in the request scope of the row `intake`. Each model request and GitHub request of the pass SHALL carry that job as its `row` label.

#### Scenario: A scoped intake sends a model request
- **WHEN** `run_intake_step` runs a scoped pass for issue 1, and the model answers through `LLMClient`
- **THEN** the points of `devops_cli_ai_requests_total`, `devops_cli_ai_tokens_total` and `devops_cli_ai_spend_usd_total` carry `row` `intake`, and none carries `other`

### Requirement: A new issue makes intake due at the next poll
The poll SHALL run intake when the repository has an issue newer than the newest issue that the intake record keeps, also before intake's interval. An intake round SHALL keep the newest issue as the round starts. A scoped pass SHALL keep it as it was. A record with no newest issue SHALL make intake due only for a row that never succeeded, and only when the repository has an issue. A newer pull request SHALL not make intake due.

#### Scenario: The delivery of a new issue is lost
- **WHEN** intake decided candidate 1, candidate 2 opens, no scoped pass runs for it, and a poll comes five minutes later
- **THEN** the poll runs intake and the model judges candidate 2

#### Scenario: A new pull request
- **WHEN** a pull request opens after the last intake round, and no issue opens
- **THEN** the next poll runs no intake

#### Scenario: The scoped intake pass decided the new issue
- **WHEN** the scoped pass of new candidate 2 decided it, and a poll comes four minutes later
- **THEN** the poll runs intake, the model judges nothing in that round, and the poll after it runs no intake

#### Scenario: A repository that had only scoped passes
- **WHEN** the intake record has no newest issue, the intake row never succeeded, and the repository has an issue
- **THEN** the intake row is due, and it is not due when the row succeeded before or when the repository has no issue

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

### Requirement: A settled urgent placement makes alternatives due
While the alternatives check is on, a round SHALL give the row `alternatives` the key `("internal", "roadmap", "urgent_placed")` when an open P0 or P1 item that the check can take became eligible since the row's last success. The check can take a New or Ready item of a trusted author that has no claim and no check, is no tracker and no task, and is not in the retry delay. Another item SHALL NOT give the key.

#### Scenario: A P1 item that intake placed
- **WHEN** the `roadmap-intake` unit placed a P1 item with no check at a time T, every row is fresh by its interval, and a round runs at T plus 5 minutes and again at T plus 10 minutes
- **THEN** the first round runs no model row, and the second runs the row `alternatives` with the key `("internal", "roadmap", "urgent_placed")` in its batch

#### Scenario: A check of a P1 item already exists
- **WHEN** the open P1 item holds a check, its last Priority label event is 11 minutes old, and every row is fresh by its interval
- **THEN** the row `alternatives` is not due by the key

#### Scenario: A P1 item that the check cannot take
- **WHEN** an open P1 item has no check and the status In Review, its last Priority label event is 11 minutes old, and every row is fresh by its interval
- **THEN** the row `alternatives` is not due by the key

#### Scenario: A P2 item placed by intake
- **WHEN** an open P2 item has no check, its last Priority label event is 11 minutes old, and every row is fresh by its interval
- **THEN** neither the row `alternatives` nor the row `refine` is due

#### Scenario: The alternatives check is off
- **WHEN** the repository is private, an open P1 item has no check, its last Priority label event is 11 minutes old, and every row is fresh by its interval
- **THEN** the row `alternatives` is not due by the key

### Requirement: The alternatives wake fires once for each rise
An item SHALL become eligible at the later of its last Priority label event plus 600 seconds and the end of the retry delay of its failed check, or at its creation time when it has neither. A round SHALL give the key to the row `alternatives` only when that time is later than the row's last success, or the row has none. After a round of the row succeeded at or after that time, a running check unit SHALL NOT wake the row again.

#### Scenario: The check unit is in flight
- **WHEN** the round at T plus 10 minutes succeeded, the P1 item still holds no check, and a round runs at T plus 15 minutes
- **THEN** the row `alternatives` is not due by the key

#### Scenario: A failed check inside its retry delay
- **WHEN** the check of an open P1 item failed at a time F, a round runs at F plus 1 hour, and `roadmap.alternatives.retry_days` is 3 days
- **THEN** the row `alternatives` is not due by the key

#### Scenario: A failed check after its retry delay
- **WHEN** the check of an open P1 item failed at a time F, the row `alternatives` last succeeded before F plus `roadmap.alternatives.retry_days` days, that delay ended, and a round runs
- **THEN** the row `alternatives` is due with the key

#### Scenario: A new Priority after the retry delay
- **WHEN** the check of an open item failed, its retry delay ended, the row `alternatives` succeeded after that, the item then got the P1 label at a time L, and a round runs at L plus 10 minutes
- **THEN** the row `alternatives` is due with the key

### Requirement: An item that a key cannot judge does not give that key
An item with no Priority label event, no failed check and no creation time, or with a malformed `alternatives.failed_at`, SHALL NOT give the key `urgent_placed`. For that key, a malformed `alternatives.checked_at` SHALL count as a check. An item with a malformed `alternatives.checked_at`, `alternatives.job_result` or `refine.read_at` SHALL NOT give the key `urgent_checked`. Such an item SHALL NOT end the round, and the round SHALL judge the other items.

#### Scenario: An item with no time
- **WHEN** an open P1 item with the status New has no check, no Priority label event, no failed check and no creation time, the row `alternatives` has no last success, and a round runs
- **THEN** the batch of the row `alternatives` does not hold the key `("internal", "roadmap", "urgent_placed")`

#### Scenario: A malformed failure time
- **WHEN** an open P1 item with the status New has no check, no Priority label event and a malformed `alternatives.failed_at`, it was created after the last success of the row `alternatives`, every row is fresh by its interval, and a round runs
- **THEN** the round does not fail, and the row `alternatives` is not due by the key

#### Scenario: A malformed result of the check
- **WHEN** an open P1 item holds a check time, a malformed result of the check and no read time of refine, the row `refine` last succeeded before that check time, every row is fresh by its interval, and a round runs
- **THEN** the round does not fail, and the row `refine` is not due

#### Scenario: A malformed record next to an unread check
- **WHEN** one open P1 item holds a malformed result of the check, another open P1 item holds a check that refine has not read and that was written after the last success of the row `refine`, and a round runs
- **THEN** the row `refine` is due with the key `("internal", "roadmap", "urgent_checked")` in its batch

### Requirement: An unread urgent check makes refine due
A round SHALL give the row `refine` the internal key `("internal", "roadmap", "urgent_checked")` when the roadmap store holds an open P0 or P1 item whose alternatives check was written after the read time that refine recorded on the item, or that has no read time, and the check was written after the last success of the row, or the row has none, and not after the round time. A check that refine read, and a check of another Priority, SHALL wake no row.

#### Scenario: A P1 check that refine has not read
- **WHEN** an open P1 item holds an alternatives check written at a time T and no read time of refine, the row `refine` last succeeded before T, every row is fresh by its interval, and a round runs
- **THEN** the row `refine` is due with the key `("internal", "roadmap", "urgent_checked")` in its batch, and no other row of the due table is due

#### Scenario: A check written after the round time
- **WHEN** an open P1 item holds an alternatives check written at T plus 5 minutes and no read time of refine, the row `refine` last succeeded before T, every row is fresh by its interval, and a round runs at T
- **THEN** the row `refine` is not due, and a round at T plus 5 minutes makes the row `refine` due with the key

#### Scenario: A P1 check that refine read
- **WHEN** an open P1 item holds an alternatives check written at a time T and a read time of refine after T, and every row is fresh by its interval
- **THEN** the row `refine` is not due

#### Scenario: A P2 check
- **WHEN** an open P2 item holds an alternatives check and no read time of refine, and every row is fresh by its interval
- **THEN** the row `refine` is not due

### Requirement: The refine wake fires once for each rise
A round SHALL give the row `refine` the key of an unread urgent check only when the check was written after the last success of the row, or the row has none. The start of the check SHALL NOT count as the time of its write. A round that succeeded at or after the write SHALL NOT wake the row again before refine writes its read time.

#### Scenario: The refine unit of the check is in flight
- **WHEN** an open P1 item holds an alternatives check written at a time T and no read time of refine, the row `refine` last succeeded at T, every row is fresh by its interval, and a round runs at T plus 5 minutes
- **THEN** the row `refine` is not due by the key

#### Scenario: A check after the last round of refine
- **WHEN** an open P1 item holds an alternatives check written at a time T and no read time of refine, the row `refine` last succeeded at T minus 5 minutes, every row is fresh by its interval, and a round runs at T
- **THEN** the row `refine` is due with the key `("internal", "roadmap", "urgent_checked")` in its batch

#### Scenario: A round of refine while the check ran
- **WHEN** the check of an open P1 item started at a time S and was written at a later time T, the row `refine` last succeeded between S and T, the read time of refine on the item is also between S and T, and every row is fresh by its interval
- **THEN** the row `refine` is due with the key `("internal", "roadmap", "urgent_checked")` in its batch

### Requirement: A round gives the subjects of its batch to its rows
A round with a `TriggerBatch` SHALL run the row that the event of the batch makes due before the rows that only their interval makes due, and SHALL give each row the subjects of the batch: the numbers of the issues that the events are about.

#### Scenario: Subject first
- **WHEN** a batch of the event `issues` `labeled` holds the subject 42, the event makes the row `stage` due, and the interval of the row `metrics` ended
- **THEN** `run_due_jobs` runs `stage` and then `metrics`, each with the subject 42
