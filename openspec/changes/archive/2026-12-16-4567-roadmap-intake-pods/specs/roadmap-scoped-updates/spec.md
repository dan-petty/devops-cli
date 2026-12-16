## MODIFIED Requirements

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

## ADDED Requirements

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

## REMOVED Requirements

### Requirement: An issues delivery runs intake of its one issue
**Reason**: The router creates the `roadmap-intake` unit of an `issues` `opened`, `edited` or `reopened` delivery and runs no in-process scoped update, so `SCOPED_UPDATES` holds no row for these actions (#4567, ADR 0049). The rule of the pass moves to `roadmap-intake-pods`.
**Migration**: The requirement "The scoped intake pass decides its one issue" of `roadmap-intake-pods` holds its scenarios.

### Requirement: The Service runs a subscribed event's scoped update on the lane of its table row
**Reason**: The `issues` delivery no longer runs on a lane, and the row `intake` has no lane (#4567).
**Migration**: The requirement "A subscribed event runs its scoped update on the lane of its row, and an issues delivery creates the intake unit" holds the rule.

### Requirement: An edit of an Item wakes the other lanes
**Reason**: The delivery of an `issues` `edited` event creates the intake unit and starts no scoped update, so the Service has no update to wake lanes after (#4567, ADR 0049). Refine and retitle find the edit through their own `batch_keys` and due rules at the next poll.
**Migration**: None. `scoped_update_wakes_lanes` stays true only for a closed plan pull request.

### Requirement: An urgent placement wakes the alternatives lane after the settle time
**Reason**: The scoped intake that reported a placement is gone, so no update of an issue delivery reports one (#4567).
**Migration**: The requirement "A reported urgent placement wakes the alternatives lane after the settle time" holds the rule for an update that reports a placement.
