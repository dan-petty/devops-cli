## MODIFIED Requirements

### Requirement: The Service runs the check at the interval of its backlog rule
The row `alternatives` SHALL come after `refine`. It SHALL be due on a first run, every `roadmap.alternatives.interval_minutes` (239) after its last success, or every `roadmap.alternatives.backlog_interval_minutes` while its last round or the round of now counts `backlog_threshold` or more unchecked items that it can take, with no item in the retry delay. A webhook hint SHALL NOT make it due, but the key `urgent_placed` SHALL. It SHALL fail a round only when it tried items and checked none.

#### Scenario: A first run
- **WHEN** a round runs on a roadmap whose `schedule.json` holds no success of the row
- **THEN** the row runs once, after `refine`, with the job's plan and apply functions

#### Scenario: Six times a day
- **WHEN** the row succeeded 2 hours ago with no item that has no check, and a round runs
- **THEN** the row does not run, and when the row succeeded 5 hours ago it runs

#### Scenario: The backlog interval
- **WHEN** `backlog_interval_minutes` is 20 and `backlog_threshold` is 1, the last round counted 1 item with no check, and the row succeeded 25 minutes ago
- **THEN** the row runs

#### Scenario: An item in the retry delay holds no backlog cadence
- **WHEN** `backlog_interval_minutes` is 20, `backlog_threshold` is 1, the only item with no check failed 1 day ago, `roadmap.alternatives.retry_days` is 3, and the row succeeded 25 minutes ago with a round that counted that item
- **THEN** the queue of the round is 0 and the row does not run until `roadmap.alternatives.interval_minutes` passed

#### Scenario: A webhook hint
- **WHEN** a round runs with a webhook hint that makes intake due and the row succeeded 2 hours ago
- **THEN** the row does not run

#### Scenario: The key of an urgent placement
- **WHEN** every row is fresh by its interval and the batch holds the key `("internal", "roadmap", "urgent_placed")`
- **THEN** the row `alternatives` is due, and each other row of the due table is not due

#### Scenario: The limit of a round
- **WHEN** `roadmap.alternatives.limit` is 2 and 4 items have a check older than `roadmap.alternatives.recheck_days`
- **THEN** the round checks the 2 items with the oldest checks

#### Scenario: A round of the first pass
- **WHEN** 25 items of one priority have no check and the two limits are 5 and 20
- **THEN** the round checks the 20 lowest numbers and writes their checks

#### Scenario: A failed check
- **WHEN** the model call for one item fails and the call for another succeeds
- **THEN** the check of the second item is written, the failure of the first is recorded, and the row succeeds

#### Scenario: Every check fails
- **WHEN** the model call for each of 2 items fails
- **THEN** the failure of each item is recorded and the row fails, naming both

#### Scenario: A round with no item to check
- **WHEN** every eligible item has a current check or a failure inside its delay
- **THEN** the row makes no model call and succeeds

#### Scenario: A dry run lists the row
- **WHEN** `devops roadmap run --dry-run` runs on a roadmap whose rows are all due
- **THEN** its `Due:` line ends with `alternatives`, after `refine`

## ADDED Requirements

### Requirement: A round counts the unchecked items before it judges the row
Before a round judges whether `alternatives` is due, it SHALL count the open items that the check can take, that hold no check and that are not in the retry delay. It SHALL use this count as the queue of the row when it is above the recorded queue. The count SHALL come from the one listing of open items that the round reads, with no request of its own. A row with no recorded queue, as while the check is off, SHALL keep its interval. The round SHALL NOT record the count.

#### Scenario: An item comes after an empty round
- **WHEN** `backlog_interval_minutes` is 20, `backlog_threshold` is 1, the last round recorded a queue of 0, and an open New P2 item with no check exists
- **THEN** a round 19 minutes after the last success does not list the row, and a round 20 minutes after it does

#### Scenario: No item that the check can take
- **WHEN** the last round recorded a queue of 0, and the one New item has a check or failed its check 1 day ago
- **THEN** the row is due 239 minutes after its last success and not before

#### Scenario: The check is off
- **WHEN** no round recorded a queue for the row, and an open New item has no check
- **THEN** the row is due 239 minutes after its last success and not before

#### Scenario: A recorded backlog holds
- **WHEN** the last round recorded a queue of 1, and each open item has a check now
- **THEN** the row is due 20 minutes after its last success

#### Scenario: The requests of a round that is not due
- **WHEN** a round of the row runs 19 minutes after its last success with an unchecked New item
- **THEN** the round reads the open items one time and reads nothing else
