## ADDED Requirements

### Requirement: A failure of the infrastructure is tried again soon
For a failed check whose failure class is in `INFRA_CLASSES` (`infra=true` on the result line), the selection and the key `urgent_placed` SHALL use the wait of the class in `RETRY_AFTER` (1 hour) in place of `roadmap.alternatives.retry_days`. This SHALL apply to the first `CONST_ROADMAP_ALTERNATIVES_EARLY_TRIES` (3) such failures in a row on one text of the item. `alternatives.infra_failures` SHALL hold their count and `alternatives.infra_failures_body` the hash of the text.

#### Scenario: One failed call of the provider
- **WHEN** the check of a New P1 item failed with the class `provider` 59 minutes ago, and `roadmap.alternatives.retry_days` is 3
- **THEN** `select_items` does not take the item and `fast_lane_due` returns false, and 1 minute later the first takes it and the second returns true

#### Scenario: The fourth failure in a row
- **WHEN** four checks of one text failed in a row with the class `provider`
- **THEN** the item waits `roadmap.alternatives.retry_days` after the fourth failure

#### Scenario: A person edits the text
- **WHEN** a person edits the text of the item after the fourth failure
- **THEN** the item waits 1 hour after that failure, and the next failure of the infrastructure sets the count to 1

#### Scenario: A failure with another cause
- **WHEN** the job refuses the reply, the run stops at a limit of requests, or the failure class is `parser`
- **THEN** the item waits `roadmap.alternatives.retry_days`, and the record holds no `alternatives.infra_failures`

## MODIFIED Requirements

### Requirement: The check takes the items that need one, in order
`devops roadmap alternatives` SHALL take an open Item whose Status is New or Ready and that passes the check of `roadmap-author-trust`, and no other item. It SHALL take a bot item with no review approval. It SHALL take the items with no check first, by priority and then by number, and no other item while one has no check. A run with none SHALL take the items whose check is older than `roadmap.alternatives.recheck_days` (30) or whose body changed. `--limit` (5) SHALL cap the run.

#### Scenario: Unchecked items come before stale items
- **WHEN** item 4 was checked 40 days ago, items 7 and 9 have no check, item 6 was checked 2 days ago with an unchanged body, and the run has `--limit 3`
- **THEN** the run checks items 7 and 9, in that order, and does not check item 4 or item 6

#### Scenario: A round with no unchecked item takes the stale items
- **WHEN** item 4 was checked 40 days ago, item 6 was checked 2 days ago with an unchanged body, and no item has no check
- **THEN** the run checks item 4 and does not check item 6

#### Scenario: Unchecked items come by priority and then by number
- **WHEN** item 3 is P3, item 5 is P1, item 6 is P0-Critical and item 7 is P1, and none has a check
- **THEN** the run checks items 6, 5, 7 and 3, in that order

#### Scenario: A changed body is checked again
- **WHEN** item 3 was checked 2 days ago and a person edited its body since
- **THEN** the run checks item 3

#### Scenario: Only the job's own text changed
- **WHEN** item 3 was checked 2 days ago and only the job's block and the refine section of its body changed since
- **THEN** the run does not check item 3

#### Scenario: A started, blocked or untrusted item is left out
- **WHEN** one item is In Progress, one is Blocked, and one was opened by an account with no write access that the jobs do not trust
- **THEN** the run checks none of them

#### Scenario: An item of a bot
- **WHEN** the Service App's bot opened item 3 and item 4, refine's review approved item 3, and no review approved item 4
- **THEN** the run checks item 3 and item 4

#### Scenario: An item of a bot whose body changed after the review
- **WHEN** the Service App's bot opened item 3, refine's review approved it, and a person edited its body since
- **THEN** the run checks item 3

#### Scenario: An item of github-actions with no judge verdict
- **WHEN** `github-actions[bot]` opened an open New item whose job record holds no `refine.judge`
- **THEN** the run checks it

#### Scenario: An item of a bot whose review refused it
- **WHEN** the Service App's bot opened item 3 and its job record holds `refine.judge` `refused`
- **THEN** the run checks item 3

#### Scenario: An item whose check failed lately
- **WHEN** item 5 has no check, the job refused the reply of its last check 1 day ago, and `roadmap.alternatives.retry_days` is 3
- **THEN** the run does not check item 5

#### Scenario: An item whose check failed long ago
- **WHEN** item 5 has no check, its last check failed 4 days ago, and `roadmap.alternatives.retry_days` is 3
- **THEN** the run checks item 5 in the order of an item with no check

### Requirement: A failed check is recorded and tried again later
`devops roadmap alternatives --confirm` and the row SHALL record each failed check (a failed model call, a stopped run or a refused reply) in the job record of its item: its time (`alternatives.failed_at`), the class of the error (`alternatives.failed_error`) and its failure class, if any (`alternatives.failed_class`). A written check SHALL clear these keys. The reason of a stopped run SHALL hold the class of the error and its masked message. The job record SHALL hold no text of the model.

#### Scenario: One of five checks fails
- **WHEN** the row runs on 5 items without a check and the model call of one item fails
- **THEN** the round succeeds, 4 checks are written, and the job record of the failed item holds the time of the round, the class `AIClientError` and the failure class `provider`, and the item has no comment and no block

#### Scenario: A stopped run
- **WHEN** the run of an item stops with `UsageLimitExceeded`
- **THEN** the job record holds the class `UsageLimitExceeded`, and the reason in the report names the class and the message of the stop

#### Scenario: A retry after the delay
- **WHEN** the check of an item failed 4 days ago with `roadmap.alternatives.retry_days` at 3, and the next round checks it successfully
- **THEN** a check is written for the item and `alternatives.failed_at` and `alternatives.failed_error` are cleared

#### Scenario: A retry before the delay
- **WHEN** the job refused the reply of the check of an item 1 day ago with `roadmap.alternatives.retry_days` at 3, and a round runs
- **THEN** the round makes no model call for the item and its job record is unchanged

#### Scenario: A plan that is not applied
- **WHEN** a run only plans the checks and one check fails
- **THEN** the job record of the item is unchanged

### Requirement: The retry delay is a setting
The setting `roadmap.alternatives.retry_days` SHALL be an integer of at least 1, default 3. The selection SHALL NOT take an item whose last check failed less than that many days ago, unless `--item` names it or the failure is an early one of the infrastructure.

#### Scenario: The default
- **WHEN** the setting is not set
- **THEN** it is 3, and a value of 0 is refused

#### Scenario: A longer delay
- **WHEN** the setting is 7 and the check of an item failed 4 days ago
- **THEN** the run does not check the item
