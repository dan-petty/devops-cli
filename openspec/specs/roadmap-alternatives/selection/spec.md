# roadmap-alternatives/selection Specification

## Purpose
Which items `devops roadmap alternatives` takes, in what order, how a round and its rechecks are bounded, and when the check is off.

## Requirements

### Requirement: The check takes the items that need one, in order
`devops roadmap alternatives` SHALL take an open Item whose Status is New or Ready and that passes the check of `roadmap-author-trust`, and SHALL take no other item. It SHALL take an item of a bot with no approval of refine's review. It SHALL take the items with no check first, lowest number first, then the items whose last check is older than `roadmap.alternatives.recheck_days` (default 30) or whose body changed since the check, the oldest check first. `--limit` (default 5) SHALL cap the run.

#### Scenario: Unchecked items come before stale items
- **WHEN** item 4 was checked 40 days ago, items 7 and 9 have no check, item 6 was checked 2 days ago with an unchanged body, and the run has `--limit 3`
- **THEN** the run checks items 7, 9 and 4, in that order, and does not check item 6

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
- **WHEN** item 5 has no check, its last check failed 1 day ago, and `roadmap.alternatives.retry_days` is 3
- **THEN** the run does not check item 5

#### Scenario: An item whose check failed long ago
- **WHEN** item 5 has no check, its last check failed 4 days ago, and `roadmap.alternatives.retry_days` is 3
- **THEN** the run checks item 5 in the order of an item with no check

### Requirement: One item can be named
`--item` SHALL check the one item it names whenever it is open, whoever opened it and whatever its Status, and SHALL check no other item.

#### Scenario: An item named by number
- **WHEN** `--item` names an open item that an account with no write access opened and that was checked 2 days ago
- **THEN** the run checks that item and no other item

### Requirement: The recheck window is a setting
The setting `roadmap.alternatives.recheck_days` SHALL be an integer of at least 1, default 30, and SHALL decide when a check is old.

#### Scenario: A short window
- **WHEN** the setting is 7 and an item was checked 10 days ago
- **THEN** the run checks the item again

### Requirement: The limit of a round is a setting
`roadmap.alternatives.limit` (default 5, at least 1) SHALL be the number of items that the row and `devops roadmap alternatives` check in one run when every eligible item has a check. `roadmap.alternatives.first_pass_limit` (default 20, at least 1) SHALL be that number while an eligible item has no check and its last check did not fail inside `roadmap.alternatives.retry_days`. `--limit` SHALL replace either for one run of the command.

#### Scenario: The command without --limit
- **WHEN** `roadmap.alternatives.limit` is 2 and `devops roadmap alternatives` runs without `--limit` on 4 items that have a check older than `roadmap.alternatives.recheck_days`
- **THEN** the plan checks the 2 items with the oldest checks

#### Scenario: The command with --limit
- **WHEN** `roadmap.alternatives.first_pass_limit` is 20 and the command runs with `--limit 3` on 4 unchecked items
- **THEN** the plan checks 3 items

#### Scenario: A first pass
- **WHEN** 25 items have no check, `roadmap.alternatives.limit` is 5 and `roadmap.alternatives.first_pass_limit` is 20
- **THEN** the plan checks the 20 lowest numbers

#### Scenario: Every item has a check
- **WHEN** 8 items have a check older than `roadmap.alternatives.recheck_days`, `roadmap.alternatives.limit` is 5 and `roadmap.alternatives.first_pass_limit` is 20
- **THEN** the plan checks 5 items

#### Scenario: Items with a check join a first pass
- **WHEN** 3 items have no check, 10 items have a check older than `roadmap.alternatives.recheck_days`, and the two limits are 5 and 20
- **THEN** the plan checks the 3 unchecked items and then the 10 with the oldest checks

#### Scenario: A failed item does not hold the first pass
- **WHEN** the only 2 items with no check failed 1 day ago, `roadmap.alternatives.retry_days` is 3, and 8 items have a check older than `roadmap.alternatives.recheck_days`
- **THEN** the plan checks 5 items

### Requirement: The Service runs the check six times a day
The due table of the roadmap SHALL hold the row `alternatives` in `MODEL_LANE_ROWS`, after `refine`. The row SHALL be due on a first run and every `DEFAULT_ROADMAP_ALTERNATIVES_INTERVAL_MINUTES` (239) after its last success, and SHALL be due by no webhook hint. It SHALL check in a round the items that the limit of a round allows, and SHALL fail the round only when it tried items and checked none. `devops roadmap run --dry-run` SHALL list the row when it is due.

#### Scenario: A first run
- **WHEN** a round runs on a roadmap whose `schedule.json` holds no success of the row
- **THEN** the row runs once, after `refine`, with the job's plan and apply functions

#### Scenario: Six times a day
- **WHEN** the row succeeded 2 hours ago and a round runs
- **THEN** the row does not run, and when the row succeeded 5 hours ago it runs

#### Scenario: A webhook hint
- **WHEN** a round runs with a webhook hint that makes intake due and the row succeeded 2 hours ago
- **THEN** the row does not run

#### Scenario: The limit of a round
- **WHEN** `roadmap.alternatives.limit` is 2 and 4 items have a check older than `roadmap.alternatives.recheck_days`
- **THEN** the round checks the 2 items with the oldest checks

#### Scenario: A round of the first pass
- **WHEN** 25 items have no check and the two limits are 5 and 20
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

### Requirement: A failed check is recorded and tried again later
`devops roadmap alternatives --confirm` and the row SHALL record each failed check, whether a failed model call, a stopped run or a refused reply, in the job record of its item with `alternatives.failed_at` (the time of the failure) and `alternatives.failed_error` (the class of the error). A written check SHALL clear both keys. The reason of a stopped run SHALL hold the class of the error and its masked message, and the job record SHALL hold no text of the model.

#### Scenario: One of five checks fails
- **WHEN** the row runs on 5 items without a check and the model call of one item fails
- **THEN** the round succeeds, 4 checks are written, and the job record of the failed item holds the time of the round and the class `AIClientError`, and the item has no comment and no block

#### Scenario: A stopped run
- **WHEN** the run of an item stops with `UsageLimitExceeded`
- **THEN** the job record holds the class `UsageLimitExceeded`, and the reason in the report names the class and the message of the stop

#### Scenario: A retry after the delay
- **WHEN** the check of an item failed 4 days ago with `roadmap.alternatives.retry_days` at 3, and the next round checks it successfully
- **THEN** a check is written for the item and `alternatives.failed_at` and `alternatives.failed_error` are cleared

#### Scenario: A retry before the delay
- **WHEN** the check of an item failed 1 day ago with `roadmap.alternatives.retry_days` at 3, and a round runs
- **THEN** the round makes no model call for the item and its job record is unchanged

#### Scenario: A plan that is not applied
- **WHEN** a run only plans the checks and one check fails
- **THEN** the job record of the item is unchanged

### Requirement: The retry delay is a setting
The setting `roadmap.alternatives.retry_days` SHALL be an integer of at least 1, default 3, and and the selection SHALL NOT take an item whose last check failed less than that many days ago, unless `--item` names it.

#### Scenario: The default
- **WHEN** the setting is not set
- **THEN** it is 3, and a value of 0 is refused

#### Scenario: A longer delay
- **WHEN** the setting is 7 and the check of an item failed 4 days ago
- **THEN** the run does not check the item

### Requirement: A skip-class item is not-applicable with no model call
The check SHALL give the verdict `not-applicable`, with no model call and no web search, to an item whose title has the Conventional Commit type `test`, `docs`, `refactor`, `chore`, `ci` or `perf`, and to a `fix` item whose body holds `Traceback (most recent call last)`. The block SHALL name the class: the type, or `fix-with-stack-trace`. The reference step of such an item SHALL send the rule queries only. An item of any other type, and an item with no type, SHALL NOT be a skip class.

#### Scenario: Each type is a skip class
- **WHEN** the check runs on six items whose titles have the types `test`, `docs`, `refactor`, `chore`, `ci` and `perf`
- **THEN** each check has the verdict `not-applicable`, each block names the type, no comment is posted, and the model received no request and no web search ran

#### Scenario: The base rule of one agent run holds for non-skip items only
- **WHEN** the check runs on a skip-class item
- **THEN** no agent run happens for it, and the rule "The check of one item SHALL be one agent run" of the requirement "The agent finds facts with three tools only" holds for an item that is not a skip class

#### Scenario: A fix with a stack trace
- **WHEN** the check runs on an item titled `fix(roadmap): a crash` whose body holds `Traceback (most recent call last)`
- **THEN** the check has the verdict `not-applicable`, the block names `fix-with-stack-trace`, no comment is posted, and the model received no request

#### Scenario: A fix with no stack trace
- **WHEN** the check runs on an item titled `fix(roadmap): a crash` whose body holds no traceback
- **THEN** the model receives a request for the item

#### Scenario: A type that is no skip class
- **WHEN** the check runs on items whose titles have the types `feat`, `build` and `style`, and on an item whose title has no type
- **THEN** the model receives a request for each of them

#### Scenario: A skip class with an unpaired marker
- **WHEN** the body of a skip-class item holds the start marker of the block with no end marker
- **THEN** the item is skipped with a named reason and nothing is written for it

#### Scenario: A docs item sends the rule queries
- **WHEN** the check runs on an item titled `docs(roadmap): a change` whose body holds an import statement and a code span
- **THEN** the reference step sends the two rule queries, the fake model client records no call, and the verdict is `not-applicable`

### Requirement: The check is off without a public repository and a search provider
The check SHALL be off when the repository is private, when its visibility cannot be read, or when no search provider is configured. The plan SHALL say why, and the run SHALL make no model call, no search and no write.

#### Scenario: A private repository
- **WHEN** the repository is private
- **THEN** the plan says that the check is off because the repository is private, and no search runs

#### Scenario: No search provider
- **WHEN** the repository is public and no search provider is configured
- **THEN** the plan says that no search provider is configured, and no search runs

### Requirement: Alternatives leaves out a claimed item
`alternatives.select_items` without `--item` SHALL skip any item claimed by `owner/human` or `owner/agent` (`claimed_by(item) is None`), while keeping items labelled `owner/service`.

#### Scenario: Human and agent claims are skipped while service claim stays eligible
- **WHEN** eligible New items hold `owner/human`, `owner/agent`, and `owner/service`
- **THEN** `alternatives.select_items` selects only the `owner/service` item
