## RENAMED Requirements

- FROM: `### Requirement: A critical placement wakes the other lanes`
- TO: `### Requirement: An urgent placement wakes the alternatives lane after the settle time`

## MODIFIED Requirements

### Requirement: An urgent placement wakes the alternatives lane after the settle time
After a scoped update that places a P0 or a P1 item, the Service SHALL enqueue the internal key `("internal", "roadmap", "urgent_placed")` with the issue subject, 600 seconds later, on the lanes whose rows declare it (the lane of `alternatives`, and any lane grouped with it), and on no other lane. It SHALL enqueue no key of the delivery for the placement. The Service SHALL cancel a timer that did not end when it stops.

#### Scenario: An opened issue that intake places as a P0 item
- **WHEN** a signed `issues` `opened` delivery names an issue that the scoped intake places as a P0 or a P1 item
- **THEN** the Service holds a timer of 600 seconds, and when it ends the lane of `alternatives` gets the key `("internal", "roadmap", "urgent_placed")` with the issue as its subject, and no other lane receives a trigger

#### Scenario: A placement of another priority
- **WHEN** a signed `issues` `opened` delivery names an issue that the scoped intake places as a P2 item
- **THEN** the Service starts no timer and no lane receives a trigger

#### Scenario: The stop of the Service
- **WHEN** the Service stops while a timer of a placement did not end
- **THEN** the timer is cancelled and no trigger is enqueued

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

## ADDED Requirements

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
