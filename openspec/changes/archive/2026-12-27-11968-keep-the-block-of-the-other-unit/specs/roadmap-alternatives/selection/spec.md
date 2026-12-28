# roadmap-alternatives/selection Specification Delta

## MODIFIED Requirements

### Requirement: The check takes the items that need one, in order
`devops roadmap alternatives` SHALL take an open New or Ready Item that passes the check of `roadmap-author-trust`, and no other item. It SHALL take a bot item with no review approval. It SHALL take the items with no check first, by priority and then by number, and no other item while one has no check. A run with none SHALL take the items whose check is older than `roadmap.alternatives.recheck_days` (30), whose text changed, or whose block is gone. `--limit` (5) SHALL cap the run.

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

#### Scenario: The block of the check is gone
- **WHEN** item 3 was checked 2 days ago, its text is unchanged, its record holds the verdict, and its body holds no block
- **THEN** the run checks item 3, its body holds the block again, and the next run does not check item 3

#### Scenario: A block that is gone on an item that no run takes
- **WHEN** a closed item, an item with an owner and a Blocked item hold a verdict and no block
- **THEN** the run checks none of them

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
