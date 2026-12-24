## REMOVED Requirements

### Requirement: The check of an urgent item wakes the refine lane
**Reason**: The Service has no lane, and the row `alternatives` writes no check: it submits one `roadmap-alternatives` Workflow for each item, and the pod writes the check. No code sends the internal key `("internal", "roadmap", "urgent_checked")`.
**Migration**: None. The requirement "An unread urgent check makes refine due" replaces it.

### Requirement: A round where intake placed a P0 or a P1 item makes refine due
**Reason**: The row `intake` only submits the `roadmap-intake` Workflow and returns an empty outcome, so no round knows that a placement happened. The placed item is in the roadmap store with its Priority label, and the row `refine` does not act on a placement: the row `alternatives` does.
**Migration**: None. The requirement "A settled urgent placement makes alternatives due" replaces it.

## ADDED Requirements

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
A round SHALL give the row `refine` the internal key `("internal", "roadmap", "urgent_checked")` when the roadmap store holds an open P0 or P1 item whose alternatives check was written after the read time that refine recorded on the item, or that has no read time, and the check was written after the last success of the row, or the row has none. A check that refine read, and a check of another Priority, SHALL wake no row.

#### Scenario: A P1 check that refine has not read
- **WHEN** an open P1 item holds an alternatives check written at a time T and no read time of refine, the row `refine` last succeeded before T, every row is fresh by its interval, and a round runs
- **THEN** the row `refine` is due with the key `("internal", "roadmap", "urgent_checked")` in its batch, and no other row of the due table is due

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
