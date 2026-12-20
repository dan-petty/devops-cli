# roadmap-scoped-updates Specification

## Purpose
The update that a subscribed webhook event of the roadmap runs at once, scoped to what its delivery carries, and the record that keeps the reconciling poll from doing that update again or from skipping a change that it did not handle.

## Requirements

### Requirement: An event with no scoped update stays a hint
`run_scoped_update` SHALL return None for an event or an action that has no row in `SCOPED_UPDATES`, and SHALL do nothing.

#### Scenario: A closed issue and a check suite that requests checks
- **WHEN** a delivery of `issues` `closed`, or of `check_suite` `requested`, is given
- **THEN** `run_scoped_update` returns None and the store records no write

#### Scenario: A closed issue and an opened pull request
- **WHEN** a delivery of `issues` `closed`, or of `pull_request` `opened`, is given
- **THEN** `run_scoped_update` returns None and the store records no write

### Requirement: A scoped update writes no last success
A scoped update, and a scoped intake pass of a `roadmap-intake` unit, SHALL write no job's last success to `schedule.json`.

#### Scenario: Scoped intake after an earlier intake round
- **WHEN** intake's last success is half an hour old and `run_intake_step` runs with `item_number` for one issue
- **THEN** `schedule.json` holds the same last success for intake as before

### Requirement: The reconciling poll decides a lost delivery and not a handled one
After a scoped intake pass, the next poll SHALL run intake when another fresh candidate is open, also before intake's hourly interval. That intake SHALL decide the other candidate and SHALL not decide the issue of the scoped pass again.

#### Scenario: One delivered and one lost event
- **WHEN** the scoped intake pass of candidate 2 ran, the delivery of candidate 1 (`opened` or `reopened`) is lost, and a poll comes five minutes later, before intake's interval
- **THEN** the poll runs intake, the model judges candidate 1, and the model judged candidate 2 only once, in the scoped pass

### Requirement: A scoped update keeps the record that a capped round left
A scoped intake pass SHALL add the issue that it decided to the intake record, SHALL keep every other entry, and SHALL keep intake due when the record was due.

#### Scenario: A scoped update after a capped round
- **WHEN** a round decides five of seven candidates and leaves a fresh one, and a scoped intake pass runs for candidate 6
- **THEN** the record holds the entries of candidates 1 to 6 and stays due, and the next poll decides candidate 7 alone

### Requirement: The requests of a scoped update name its job row
`run_scoped_update` SHALL run the runner of a scoped update in the request scope of the update's job, and `run_intake_step` SHALL run in the request scope of the row `intake`. Each model request and GitHub request of the update or of the pass SHALL carry that job as its `row` label, the same row as the job counter.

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

#### Scenario: The scoped update decided the new issue
- **WHEN** the scoped pass of new candidate 2 decided it, and a poll comes four minutes later
- **THEN** the poll runs intake, the model judges nothing in that round, and the poll after it runs no intake

#### Scenario: A repository that had only scoped passes
- **WHEN** the intake record has no newest issue, the intake row never succeeded, and the repository has an issue
- **THEN** the intake row is due, and it is not due when the row succeeded before or when the repository has no issue

### Requirement: A webhook key makes only the rows that declare it due
A row SHALL be due by a key only when its `batch_keys` hold that key. `refine` SHALL declare `edited`, `labeled` and `unlabeled`, `retitle` SHALL declare `edited`, and `stage` and `implement` SHALL declare `labeled`, `unlabeled`, `closed` and the `pull_request` key `closed`. `alternatives` SHALL declare no webhook key. `alternatives` SHALL declare the internal key `urgent_placed` and `refine` the internal key `urgent_checked`, which no delivery carries.

#### Scenario: A labeled delivery
- **WHEN** every row is fresh by its interval and a signed `issues` `labeled` delivery arrives
- **THEN** `refine`, `stage` and `implement` are due, and `intake`, `retitle` and `alternatives` are not

#### Scenario: A closed plan pull request makes the stage and implement rows due
- **WHEN** every row of the due table is fresh by its interval and the batch holds the key `("webhook", "pull_request", "closed")`
- **THEN** the `stage` and `implement` rows are due, and each other row of the due table is not due

#### Scenario: An opened delivery
- **WHEN** every row is fresh by its interval and a signed `issues` `opened` delivery arrives
- **THEN** neither `refine` nor `alternatives` is due

#### Scenario: The key of an urgent check
- **WHEN** every row is fresh by its interval and the batch holds the key `("internal", "roadmap", "urgent_checked")`
- **THEN** `refine` is due, and each other row of the due table is not due

### Requirement: A pull request, review or check suite delivery runs the watch row scoped to its pull requests
`SCOPED_UPDATES` SHALL hold a row for each action that a pull request, a pull request review or a check suite delivery carries, with the job `watch` and a runner that runs `watch_round` narrowed to the pull request numbers of the delivery, on the lane of the row `watch`. The runner SHALL write no job's last success, and a delivery of the App's own bot SHALL run no scoped update.

#### Scenario: A pull request delivery runs the scoped watch round
- **WHEN** a signed `pull_request` delivery with the action `synchronize` names pull request 42, and the store holds open staged drafts 42 and 43
- **THEN** the scoped update runs `watch_round` for pull request 42 and reads no pull request 43

#### Scenario: A check suite delivery names every pull request of the suite
- **WHEN** a signed `check_suite` delivery with the action `completed` holds pull requests 42 and 43
- **THEN** the delivery names 42 and 43, and the scoped round reads both

#### Scenario: A delivery that matches no staged draft sends no request
- **WHEN** a signed delivery names pull request 99, and no open item records pull request 99
- **THEN** the scoped round sends no `GET pulls` request and no check-runs request, and returns the empty round result

#### Scenario: A delivery of the App's own bot starts nothing
- **WHEN** a signed `pull_request` delivery carries the login of the App's bot as its sender
- **THEN** the consumer refuses the delivery and runs no scoped update

### Requirement: An issue comment delivery runs the row that its text wakes
The roadmap consumer SHALL run the scoped update that `scoped_update_of` gives a trusted `issue_comment` delivery, on the lane of that row: the `implement` row when the comment body is the retry command, and the `refine` row otherwise. The `refine` update SHALL create the `roadmap-refine` unit of the item that the comment names and run no refine round in the Service. The delivery SHALL queue no whole round and write no due mark.

#### Scenario: A retry comment clears the stop and submits a Job
- **WHEN** a test delivers a signed trusted `implement: retry` comment for a Blocked issue that holds a Service stop
- **THEN** `scoped_update_of` gives the `implement` row, the stop clears through the retry rule, and the row submits one runner Job

#### Scenario: A trusted reply runs the refine row
- **WHEN** a test delivers a signed trusted comment that is not the retry command on an open issue
- **THEN** `scoped_update_of` gives the `refine` row, the update creates one `roadmap-refine` Workflow for that item number and calls no model, and no whole round is queued on any lane

### Requirement: A closed plan pull request wakes the lanes of its rows
After the scoped watch round of a `pull_request` `closed` delivery, the Service SHALL enqueue the trigger `("webhook", "pull_request", "closed")`, with the pull request as its subject, on each lane of the repository but the lane of the update. When `service.lanes` puts another row into the lane of the update, the Service SHALL also enqueue the trigger on that lane.

#### Scenario: A closed plan pull request wakes the lanes of its rows
- **WHEN** a signed `pull_request` `closed` delivery names pull request 42 and the scoped watch round runs on the lane `watch`
- **THEN** the Service enqueues the trigger `("webhook", "pull_request", "closed")` with 42 as its subject on each lane but the lane `watch`

### Requirement: Scoped wake filter
A scoped update SHALL wake only the lanes whose `batch_keys` declare its key or whose due stamp names the job.

#### Scenario: Labeled scoped update
- **WHEN** A scoped `issues.labeled` update ends for the stage job.
- **THEN** `lanes_to_wake` returns only the lanes whose batch keys declare `issues` `labeled` or whose due stamp names the stage job.

### Requirement: The check of an urgent item wakes the refine lane
When a round of the row `alternatives` writes the check of a P0 or a P1 item, the Service SHALL enqueue the internal key `("internal", "roadmap", "urgent_checked")` on the lanes whose rows declare it, at once, after the row succeeded. A run with no waker, such as the command line, SHALL wake no lane. The write of the bot sends no webhook, so the key is the only wake.

#### Scenario: A check of a P1 item
- **WHEN** the row `alternatives` succeeds and its outcome says that it checked an urgent item
- **THEN** the lane of `refine` of the repository gets the key `("internal", "roadmap", "urgent_checked")`

#### Scenario: A check of another priority
- **WHEN** the row `alternatives` succeeds and its outcome does not say that it checked an urgent item
- **THEN** no lane gets a key

#### Scenario: A failed round
- **WHEN** the row `alternatives` fails
- **THEN** no lane gets a key

### Requirement: A round where intake placed a P0 or a P1 item makes refine due
In a round where the rows `intake` and `refine` run together, `refine` SHALL be due when the outcome of `intake` counts a placed item with the Priority critical, P0 or P1. A placed item of another Priority SHALL NOT make it due.

#### Scenario: A P1 placement in the round
- **WHEN** intake places a P1 item in a round and every row is fresh by its interval
- **THEN** `refine` is due in that round

#### Scenario: A P2 placement in the round
- **WHEN** intake places a P2 item in a round and every row is fresh by its interval
- **THEN** `refine` is not due in that round

### Requirement: A subscribed event runs its scoped update on the lane of its row, and an issues delivery creates the intake unit
The roadmap consumer SHALL create the `roadmap-intake` Workflow of an `issues` `opened`, `edited` or `reopened` delivery that names an issue, queue no round on any lane for it, and keep no lane named `intake`. It SHALL run each other event that `scoped_update_of` matches on `lane_of_row` without queueing unscoped full rounds (`lane=None`). Non-scoped events SHALL wake only lanes whose `batch_keys` declare them. The row `intake` SHALL run in the lane of `retitle`.

#### Scenario: A subscribed issues delivery creates the intake unit
- **WHEN** a signed delivery of `issues` `opened`, `edited` or `reopened` with an issue number arrives, and no hold is active
- **THEN** the Service creates one `roadmap-intake` Workflow for that issue, queues no round on any lane, and holds no lane `intake`

#### Scenario: A subscribed pull request delivery runs on a no-model row lane
- **WHEN** a signed delivery of `pull_request` `synchronize` names pull request 42, and the Service runs the default lanes
- **THEN** the Service runs the scoped watch round on the worker of the lane `watch`, and queues no full round on another lane

#### Scenario: An unscopeable event keeps a whole-round hint
- **WHEN** a signed delivery of `issues` with an action that is not `opened`, `edited` or `reopened`, or a delivery that names no issue number, no pull request number and carries no release, arrives
- **THEN** the Service enqueues triggers only on lanes whose `batch_keys` declare that key (or no lane when unrouted) with explicit lane names

### Requirement: A reported urgent placement wakes the alternatives lane after the settle time
After a scoped update whose outcome counts a placed P0 or P1 item, the Service SHALL enqueue the internal key `("internal", "roadmap", "urgent_placed")` with the issue subject, 600 seconds later, on the lanes whose rows declare it, and on no other lane. It SHALL enqueue no key of the delivery for the placement, and SHALL cancel a timer that did not end when it stops. A `roadmap-intake` unit reports no placement, so the alternatives row takes a new urgent item at its own interval.

#### Scenario: A scoped update that reports an urgent placement
- **WHEN** the scoped update of a signed delivery returns an outcome that counts a placed P0 or P1 item
- **THEN** the Service holds a timer of 600 seconds, and when it ends the lane of `alternatives` gets the key `("internal", "roadmap", "urgent_placed")` with the issue as its subject, and no other lane receives a trigger

#### Scenario: An outcome that reports no urgent placement
- **WHEN** the scoped update of a signed delivery returns an outcome that counts no urgent placement
- **THEN** the Service starts no timer and no lane receives a trigger

#### Scenario: The stop of the Service
- **WHEN** the Service stops while a timer of a placement did not end
- **THEN** the timer is cancelled and no trigger is enqueued
