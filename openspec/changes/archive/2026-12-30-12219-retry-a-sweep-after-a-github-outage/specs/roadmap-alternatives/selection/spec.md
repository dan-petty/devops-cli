## MODIFIED Requirements

### Requirement: A failure of the infrastructure is tried again soon
For a failed check whose failure class is in `INFRA_CLASSES` (`infra=true` on the result line), the selection and the key `urgent_placed` SHALL use the wait of the class in `RETRY_AFTER` in place of `roadmap.alternatives.retry_days`. This SHALL apply to the first `CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES` (3) such failures in a row on one text of the item. `alternatives.infra_failures` SHALL hold their count and `alternatives.infra_failures_body` the hash of the text.

#### Scenario: One failed call of the provider
- **WHEN** the check of a New P1 item failed with the class `provider` 59 minutes ago, and `roadmap.alternatives.retry_days` is 3
- **THEN** `select_items` does not take the item and `fast_lane_due` returns false, and 1 minute later the first takes it and the second returns true

#### Scenario: An outage of GitHub
- **WHEN** the check of an item failed with the class `network`
- **THEN** the item waits 5 minutes after that failure

#### Scenario: The fourth failure in a row
- **WHEN** four checks of one text failed in a row with the class `provider`
- **THEN** the item waits `roadmap.alternatives.retry_days` after the fourth failure

#### Scenario: A person edits the text
- **WHEN** a person edits the text of the item after the fourth failure
- **THEN** the item waits 1 hour after that failure, and the next failure of the infrastructure sets the count to 1

#### Scenario: A failure with another cause
- **WHEN** the job refuses the reply, the run stops at a limit of requests, or the failure class is `parser`
- **THEN** the item waits `roadmap.alternatives.retry_days`, and the record holds no `alternatives.infra_failures`
