# roadmap-alternatives Specification

## Purpose
The check of `devops roadmap alternatives`: which open items it takes and in what order, how the agent run finds an open, maintained tool for an item, what the job validates in the reply, and what it writes to the issue.

## Requirements

### Requirement: The check takes the items that need one, in order
`devops roadmap alternatives` SHALL take an open Item whose Status is New or Ready and that passes the check of `roadmap-author-trust`, and SHALL take no other item. It SHALL take the items with no check first, lowest number first, then the items whose last check is older than `roadmap.alternatives.recheck_days` (default 30) or whose body changed since the check, the oldest check first. `--limit` (default 5) SHALL cap the run.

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
- **THEN** the run checks item 3 and does not check item 4

#### Scenario: An item of a bot whose body changed after the review
- **WHEN** the Service App's bot opened item 3, refine's review approved it, and a person edited its body since
- **THEN** the run does not check item 3 until a refine round reviews the new body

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

### Requirement: The agent finds facts with three tools only
The check of one item SHALL be one agent run with the tools `search_web`, `github_repository` and `deps_dev_package`. `search_web` SHALL run at most `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches of 5 results each, and the two fact tools SHALL make at most `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` reads together. A tool SHALL answer a failed read, or a read over its limit, as text. `pypi_package` MUST NOT exist, and no module of the roadmap package SHALL hold `pypi.org/pypi`.

#### Scenario: The search limit
- **WHEN** the model calls the web search tool four times for one item
- **THEN** three calls search and the fourth answers that the limit is reached

#### Scenario: CARGO and PYPI package facts
- **WHEN** `deps_dev_package` reads the package record of a package for its default version, and then the version record of that version, for the pair CARGO and serde and for the pair PYPI and httpx; the test calls `deps_dev_package` for the pair CARGO and serde and for the pair PYPI and httpx, with recorded deps.dev answers for the package and the version endpoints
- **THEN** the tool returns the latest version, the license and the publish date of each package

#### Scenario: A PyPI package that states its license in a field other than the SPDX expression
- **WHEN** the model calls `deps_dev_package` for the pair PYPI and httpx, and the version record of the default version holds the license MIT
- **THEN** the answer gives MIT as the license, and it says that the license is not stated when the version record holds no license entry

#### Scenario: A repository with no release
- **WHEN** the model calls the repository tool for a repository that has no release
- **THEN** the answer gives the license, the last push and the star count, and says that the repository has no release

#### Scenario: No PyPI JSON path remains
- **WHEN** the test runs the command `git grep -n pypi.org/pypi src/devops_cli/roadmap`
- **THEN** the command returns no line

### Requirement: The request holds the item and the replies
The request to the model SHALL hold the item's title, its body without the record block and without the job's block, and the budget. It SHALL also hold the comments of trusted authors after the job's last comment, or every comment of trusted authors when the job left none. A trusted author is a person with write access or the Service App's bot (`roadmap-author-trust`). A comment of any other account SHALL NOT reach the model. The prompt SHALL name the package systems of the repository.

#### Scenario: A request
- **WHEN** an item with a body, a job block and two comments after the job's last comment is checked
- **THEN** the request holds the title, the body without the block, the two comments in `replies`, and the budget of `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES` searches and `CONST_ROADMAP_ALTERNATIVES_MAX_FACT_READS` fact reads

#### Scenario: A comment of an account that the jobs do not trust
- **WHEN** an account with the association NONE, `dependabot[bot]` and the owner comment on an item, and the first account also writes the marker of the job
- **THEN** the `replies` of the request hold the comment of the owner only

#### Scenario: Rust profile prompt
- **WHEN** the package systems come from the project profile of the clone, and the test renders the prompt with `alternatives_prompt` for a repository whose project profile holds CARGO
- **THEN** the prompt names CARGO and does not name PYPI

#### Scenario: A run with no clone
- **WHEN** the package systems come from the purl type of each package of the inventory, and the test calls `package_systems_of` with no clone and an inventory built by `read_inventory` from a store seeded with the purl `pkg:cargo/serde@1.0.0`
- **THEN** the systems hold CARGO and no PYPI

### Requirement: The job sets whether a tool is maintained
The job SHALL set `maintained` from the facts that a tool read, and the model SHALL NOT write it. A tool SHALL be maintained when its repository is not archived and its last push is within 12 months, or, for a package whose repository no tool read, when the deps.dev publish date of its default version is within 12 months.

#### Scenario: An archived repository
- **WHEN** the reply names a covering tool whose repository the repository read shows as archived
- **THEN** the check records the tool as not maintained

#### Scenario: A repository that is quiet for two years
- **WHEN** the reply names a covering tool whose repository read gives a last push two years ago
- **THEN** the check records the tool as not maintained

#### Scenario: A package with no repository read
- **WHEN** `deps_dev_package` returns a publish date within 12 months and no repository read gives a last push
- **THEN** the check records the tool as maintained

### Requirement: The job refuses a reply with a source no tool returned
The job SHALL refuse a reply whose `sources` or `tool_url` cite a URL that no tool returned in this run, and a `covers` or `partly` verdict with no tool, or with a tool whose facts no tool read. It SHALL skip that item and write no check for it, write the checks of the other items, record the failure of the skipped item, and then fail with an error that names each skipped item and its reason only when it wrote no check.

#### Scenario: A made-up URL
- **WHEN** a reply cites `https://example.com/invented` and no tool returned that URL, and the check of another item succeeds
- **THEN** the item is skipped, no check is written for it, the other item is written, and the run does not fail

#### Scenario: Not-applicable after a tool ran
- **WHEN** a reply gives the verdict `not-applicable` and the run made a search or a fact read
- **THEN** the item is skipped with a named reason and no check is written for it

#### Scenario: A model call fails
- **WHEN** the model call of one item fails and the call of another item succeeds
- **THEN** the run writes the second item and does not fail

#### Scenario: Rejected credentials
- **WHEN** the model refuses the key on the first item
- **THEN** the run stops at that item and writes nothing

#### Scenario: Every check fails
- **WHEN** the model call of each item fails
- **THEN** the run writes no check, and then fails with an error that names each item and its reason

### Requirement: A check writes a comment, a block and a record
With `--confirm`, a check SHALL replace the block `devops-roadmap-alternatives:start` to `:end` in the body (or add it at the end), write `reply.tool_name` in the `Tool:` line when set, and record `checked_at`, `body_hash`, `verdict`, `tool`, and `tool_name` under `alternatives`. The block SHALL hold the check result, and the comment (when posted) the result-change event. The check SHALL NOT change labels or close the issue.

#### Scenario: A marker with no partner
- **WHEN** the body holds the start marker of the block as an HTML block on a line of its own with no end marker, or the end marker as an HTML block with no start marker before it
- **THEN** the item is skipped with a named reason, no comment and no block is written for it, and the person's text is not changed

#### Scenario: Refine ignores the job's writes
- **WHEN** the job has written its block and its comment on an item that refine left waiting on a person
- **THEN** refine hashes the body without the block, takes the comment as no reply, and the item still waits and no model call is made

#### Scenario: A covering tool
- **WHEN** a run with `--confirm` checks an item and the reply names a maintained covering tool whose facts were read
- **THEN** the issue has one comment with the marker, its body has one block with the verdict, the tool, the reason, the covers and the lacks, its job record has the four keys, its labels are unchanged and it is open

### Requirement: A check posts its comment only for a first or changed result
A check SHALL post one comment with the marker `devops roadmap alternatives` when the job record holds no `alternatives.verdict`, or when its verdict or its tool differs from `alternatives.verdict` or `alternatives.tool`. A check with the same result, and a check of a skip class, which has no evidence, SHALL post no comment. Every check SHALL write the block and the record, so `alternatives.checked_at` moves.

#### Scenario: A first check
- **WHEN** a check ends for an item whose job record holds no `alternatives.verdict`
- **THEN** the check posts its comment

#### Scenario: A recheck with the same result
- **WHEN** a recheck ends with the verdict and the tool that the job record holds
- **THEN** the check posts no second comment, the block shows the new date, `alternatives.checked_at` holds the new time, and the next selection does not take the item before the recheck days pass

#### Scenario: A recheck with a new verdict or a new tool
- **WHEN** a recheck ends with a verdict that differs from the record, or with a tool that differs from the record, or with a tool where the record holds none
- **THEN** the check posts one comment and records the new verdict, the new tool and the new date

#### Scenario: A skip class with a new result
- **WHEN** an item whose record holds the verdict `none` is now titled `docs(roadmap): a page`, and a check runs
- **THEN** the block holds `not-applicable`, the record holds `not-applicable`, and the check posts no comment

### Requirement: The comment lists the searches and the tools considered
The comment SHALL be the event of a change of the result. After the marker, one line SHALL say that the result in the block of the body changed, name the result before the check (its verdict and its tool, or no check), and say that refine decides what the new result means for the item. One `<details>` block whose summary is `Searches (<count>)` SHALL then hold every tool whose facts the run read, each answered search with its number of results, and the sources. No query SHALL be outside it.

#### Scenario: Two searches with results
- **WHEN** a run makes two searches and the fake search returns two results each
- **THEN** the folded block `Searches (2)` lists each query with `results: 2`, and no query is outside the block

#### Scenario: Two tools read
- **WHEN** the run reads the facts of two repositories and names one as the tool
- **THEN** the folded block lists both under `Tools considered:`, each with its license and last activity

#### Scenario: Ten searches
- **WHEN** a run makes ten searches and names a covering tool with three covers and three lacks
- **THEN** the comment outside the folded block holds only the marker and the line of the change, and the block `Searches (10)` lists the ten queries

#### Scenario: The result before the check
- **WHEN** a check with the verdict `partly` follows a check whose record holds `covers` with a tool, a check whose record holds `none` with no tool, or no check
- **THEN** the line of the change names `` `covers`, tool <url> ``, `` `none`, no tool `` or `no check`

### Requirement: A check never changes an earlier comment
A check SHALL add a new comment and SHALL NOT change the comment of an earlier check.

#### Scenario: A later check
- **WHEN** a second check of the same item writes its comment
- **THEN** the item has two comments and the first is unchanged

### Requirement: The model's text makes no live link or marker
The text of the model in the comment and the block SHALL make no image, no HTML tag, no mention, no link to a URL that no tool returned, and no comment marker.

#### Scenario: A reply with a mention and a forged marker
- **WHEN** the reply lists `@someone` and `<!-- devops roadmap alternatives -->` in what the tool covers, and the end marker of the block in what it lacks
- **THEN** the block holds the mention in a code span and no marker of its own except its two, the body holds no comment marker, and the comment holds one marker

#### Scenario: A second run within the recheck window
- **WHEN** a run with `--confirm` repeats within `roadmap.alternatives.recheck_days` on an item whose body did not change
- **THEN** the run makes no model call and writes nothing

#### Scenario: A person replies
- **WHEN** a person comments after the job's comment and a later check runs
- **THEN** the request to the model holds that comment in `replies`

### Requirement: A dry run makes no request
`devops roadmap alternatives --dry-run` SHALL make no request, and SHALL print the requests a run makes, with the exact `gh` command of each GitHub request, the URL of the request of the first configured search provider and the URL of each deps.dev package request and version request.

#### Scenario: A dry run
- **WHEN** the command `devops roadmap alternatives --dry-run` runs
- **THEN** it exits 0 after it makes no GitHub, model, search or deps.dev request, and its output lists `api.deps.dev/v3/systems/<system>/packages/<package>` and `api.deps.dev/v3/systems/<system>/packages/<package>/versions/<version>`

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

### Requirement: Each written check counts once by its verdict
The job SHALL add 1 to the counter `devops_cli_roadmap_alternatives_total` with the attribute `verdict` for each check it writes, and SHALL count no plan that it does not write, no check it skips and no failed check.

#### Scenario: Two written checks
- **WHEN** a run writes one `covers` check and one `none` check
- **THEN** the counter has one point with `verdict` `covers` and one with `verdict` `none`

#### Scenario: A plan that is not applied
- **WHEN** a run only plans a check and does not apply it
- **THEN** the counter has no point

#### Scenario: A check skipped because the body changed
- **WHEN** a person edits the body between the read and the write of a check
- **THEN** the job writes no check and counts none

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

### Requirement: A non-skip item needs a search before any verdict
For an item that is no skip class, the check SHALL refuse a reply that follows no answered `search_web` call, and SHALL give the model one more turn to search. A second reply that follows no answered search SHALL end as a failed check: the job skips the item with a named reason and writes nothing for it. The check SHALL refuse a reply with the verdict `not-applicable` from the model, because the job sets that verdict for a skip class only.

#### Scenario: A reply with no search gets one more turn
- **WHEN** the model answers a `feat` item with the verdict `none` and no search, then searches, then answers with the verdict `none`
- **THEN** the model received three requests, the check is written with the query of the search, and the counter `devops_cli_web_searches_total` has a point

#### Scenario: Two replies with no search
- **WHEN** the model answers a `feat` item twice with a verdict and no search
- **THEN** the model received two requests, the item is skipped with the reason that the reply gives a verdict with no answered search, and nothing is written for it

#### Scenario: A not-applicable reply from the model
- **WHEN** the model searches for a `feat` item and then answers with the verdict `not-applicable`
- **THEN** the item is skipped with the reason that the job sets `not-applicable` for a skip class only, and nothing is written for it

### Requirement: The check reads the context window of the alternatives task
The run of one item SHALL pass the context window of the `alternatives` task to the investigation, so that the window ends the tools of the run before the counts do.

#### Scenario: The window reaches the run
- **WHEN** an item is checked and the window of the `alternatives` task is 65536 tokens
- **THEN** the investigation gets the window 65536

### Requirement: The check reads the ADRs of the repository
The check SHALL list the files of `docs/adr/` on the default branch once for a run, before it selects the items. It SHALL read each file named with four digits, a hyphen and a name that ends with `.md`, and keep its number, its title, its front matter and its `Considered Options` section. It SHALL read the status from the front matter, never from prose. A failed read or a front matter that does not validate SHALL stop the run, but a missing directory SHALL NOT.

#### Scenario: A file that is no ADR
- **WHEN** `docs/adr/` holds `README.md` and `0009-third.md`
- **THEN** the check keeps the third ADR only

#### Scenario: An ADR with no options
- **WHEN** an ADR has a title and no `Considered Options` section
- **THEN** the check keeps its number and its title and no options text

#### Scenario: A front matter that is not valid
- **WHEN** the front matter of `docs/adr/0011-old.md` holds an unknown key, an unknown status, or a record number that is not a quoted string of four digits
- **THEN** the read stops with an error that names `docs/adr/0011-old.md`

#### Scenario: A run of skip-class items
- **WHEN** every selected item is a skip class
- **THEN** the run reads `docs/adr/` once and makes no model call

#### Scenario: A failed read
- **WHEN** GitHub fails the read of `docs/adr/` with a server error
- **THEN** the run stops with that error and writes no check

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run`
- **THEN** its output lists the read of `docs/adr` and the read of each file of it, with the `gh` command of each

### Requirement: The check leaves out an ADR that a later ADR supersedes
The check SHALL keep only the ADRs in force: an ADR whose `status` is `accepted`, or that has no status, whose `superseded-by` is empty and whose number no `supersedes` of another ADR names. Either ADR of a supersession can say so in its front matter. An ADR that another ADR amends SHALL stay.

#### Scenario: The older ADR says so
- **WHEN** ADR 0001 has `superseded-by: ["0002"]` and ADR 0002 has no `supersedes`
- **THEN** the check keeps ADR 0002 and leaves out ADR 0001

#### Scenario: The newer ADR says so
- **WHEN** ADR 0005 has `supersedes: ["0004"]` and ADR 0004 has no `superseded-by`
- **THEN** the check leaves out ADR 0004

#### Scenario: An ADR that is not accepted
- **WHEN** ADRs have the status `proposed`, `rejected`, `deprecated` and `superseded`, an ADR has `status: accepted` and an ADR has no front matter
- **THEN** the check keeps the accepted ADR and the ADR with no front matter only

#### Scenario: An ADR that a later ADR amends or supersedes in part
- **WHEN** ADR 0004 has `amended-by: ["0014"]`, the link of an amendment or of a supersession in part, and ADR 0014 has `amends: ["0004"]`
- **THEN** the check keeps both ADRs, and the entry of ADR 0004 names ADR 0014

### Requirement: The request holds the decisions of the ADRs
The request of an item SHALL hold the key `decisions`. For each ADR in force it SHALL hold the number as four digits, the title, a line `Amended by` with each ADR of its `amended-by`, and the options, the highest number first. The text SHALL hold at most `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` tokens. The cut SHALL take whole entries, and the job SHALL log a warning that names each ADR that the cut leaves out. A repository with no `docs/adr/` SHALL send no `decisions` key.

#### Scenario: Two ADRs
- **WHEN** the repository holds ADR 0006 with `amended-by: ["0008"]`, ADR 0007, and ADR 0008 with `supersedes: ["0007"]` and `amends: ["0006"]`
- **THEN** `decisions` holds the entry of ADR 0008, then the entry of ADR 0006, and no entry of ADR 0007
- **AND** the entry of ADR 0006 holds the line `Amended by ADR 0008.` and its options

#### Scenario: The decisions are cut to the cap
- **WHEN** the entries of the ADRs hold more tokens than `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`
- **THEN** `decisions` holds whole entries only, starts with the ADR of the highest number, and holds no more tokens than the cap
- **AND** a warning names each ADR that the cut leaves out

#### Scenario: A repository with no ADR directory
- **WHEN** the repository has no `docs/adr/`
- **THEN** the request holds no `decisions` key, and the verdict is the one that the reply gives

### Requirement: A text names a tool in a form that says so
A text SHALL name a tool when it holds the full `owner/name` of the repository. It SHALL also name the tool when it holds a name of two words or more as a whole word. A name of one word SHALL name the tool only inside a code span, a link or strong emphasis. The job SHALL test the last segment of the repository or package name, and the `tool_name` of the reply. The test SHALL ignore case, and SHALL take a space, `-`, `_` and `.` as one separator.

#### Scenario: A name of two words
- **WHEN** a text says "the Argo Workflows controller" and the tool is `argoproj/argo-workflows`
- **THEN** the text names the tool

#### Scenario: A name of one word in a form that marks it
- **WHEN** a text says "Run `just` for the build." and the tool is `casey/just`
- **THEN** the text names the tool

#### Scenario: A common word in prose
- **WHEN** a text says "just add it" and the tool is `casey/just`
- **THEN** the text does not name the tool

#### Scenario: The owner and the name
- **WHEN** a text says "Run example/scanner now." and the tool is `example/scanner`
- **THEN** the text names the tool

#### Scenario: The display name of the reply
- **WHEN** a text says "DBOS Transact in-process", the tool is `dbos-inc/dbos-transact-py` and `tool_name` is "DBOS Transact"
- **THEN** the text names the tool

#### Scenario: A longer name
- **WHEN** a text says "add pytest-cov" and the tool is `pytest-dev/pytest`
- **THEN** the text does not name the tool

### Requirement: The model proposes rejected and the job confirms it

The reply MAY hold `adr` naming the ADR rejecting a `covers` or `partly` tool. Unless the tool is the item's own repository, the job SHALL give `rejected` before testing the inventory when an ADR in `decisions` has a non-chosen `Considered Options` title naming the tool as its subject, ignoring link targets, prepositions, methods, and qualifiers. The block SHALL name the ADR and keep the tool URL.

#### Scenario: Temporal and ADR 0008

- **WHEN** ADR 0008 holds the options line "Temporal and Hatchet: rejected." in strong emphasis, and the reply gives `covers` for `https://github.com/temporalio/temporal` with `adr` 8
- **THEN** the check has the verdict `rejected`, and its block holds the tool URL and names `ADR 0008`

#### Scenario: The record

- **WHEN** a run with `--confirm` writes that check
- **THEN** the job record holds the verdict `rejected` and the tool URL
- **AND** the counter `devops_cli_roadmap_alternatives_total` has a point with the `verdict` `rejected`

#### Scenario: The display name of the tool

- **WHEN** ADR 0008 says "DBOS Transact in-process (runner-up): rejected for now.", the tool is `dbos-inc/dbos-transact-py`, and the reply gives `tool_name` "DBOS Transact" and `adr` 8
- **THEN** the check has the verdict `rejected`

#### Scenario: A rejected tool that the item names

- **WHEN** the job confirms `adr` 8 and the body of the item names the tool too
- **THEN** the check has the verdict `rejected`

#### Scenario: An ADR that adopts the tool

- **WHEN** ADR 0010 names OpenSpec in its chosen option and in two options that say "rejected", and the reply gives `covers` for `https://github.com/Fission-AI/OpenSpec` with `adr` 10
- **THEN** the check has the verdict `covers` and no ADR

#### Scenario: An unmarked rejected option

- **WHEN** ADR 0018 has an option that names `google/gvisor` and no chosen or adopted option names it
- **THEN** the check has the verdict `rejected` and names ADR 0018

#### Scenario: The census replay

- **WHEN** the test reads ADR 0018 for gVisor, bubblewrap, and agent-sandbox controller, ADR 0024 for IBM Carbon and GitHub Primer, and ADR 0008 for APScheduler 4
- **THEN** each ADR rejects its tool
- **AND** ADR 0005 gives `False` for `github/codeql`

#### Scenario: A deferred option

- **WHEN** ADR 0018 names `kubernetes-sigs/agent-sandbox` only in an option that it does not measure
- **THEN** ADR 0018 rejects `kubernetes-sigs/agent-sandbox`

### Requirement: The job drops a rejection that it cannot confirm
If the job cannot confirm the ADR of a reply, it SHALL drop the number, keep the verdict of the reply and write the check. It SHALL NOT refuse the reply for that reason. A reply with a verdict that names no tool SHALL keep its verdict.

#### Scenario: An ADR that the repository does not hold
- **WHEN** the reply gives `covers` with `adr` 99 and the repository holds no ADR 0099
- **THEN** the check has the verdict `covers` and no ADR, and refine asks its question

#### Scenario: An ADR that does not name the tool
- **WHEN** the reply gives `adr` 7 for a tool that the title and the options of ADR 0007 do not name
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR that a later ADR supersedes
- **WHEN** the reply gives `adr` 4, and ADR 0005 supersedes ADR 0004
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR that the cut left out
- **WHEN** the cut of `decisions` left out ADR 0008 and the reply gives `adr` 8
- **THEN** the check has the verdict of the reply and no ADR

#### Scenario: An ADR with a verdict of no tool
- **WHEN** the reply gives the verdict `none` and `adr` 8
- **THEN** the check has the verdict `none`

### Requirement: The model proposes in-use and the job confirms it
The reply MAY hold `in_use`, and `src/devops_cli/ai/tasks/roadmap_alternatives.md` SHALL state that `in_use` covers tools named as the proposed solution. The job SHALL set `in-use` via `item_names_tool` when the verdict is `covers` or `partly`, no ADR rejected the tool, and either the text names the tool URL/`reply.tool_name` or `in_use` is true with inventory matching. The job SHALL ignore its block and refine section, and name the tool in the check.

#### Scenario: The body names the tool
- **WHEN** the reply gives `covers` for `https://github.com/example/scanner` with `in_use` true, and the body says "Run example/scanner on each file."
- **THEN** the check has the verdict `in-use` and records the tool URL

#### Scenario: A partly verdict
- **WHEN** the reply gives `partly` for a tool that the item names, with `in_use` true
- **THEN** the check has the verdict `in-use`

#### Scenario: Only the block of the check names the tool
- **WHEN** the title and the body outside the block name no tool, and the block of an earlier check names `example/scanner`
- **THEN** the check keeps the verdict `covers`

#### Scenario: Only the refine section names the tool
- **WHEN** the body outside the refine section names no tool, and the refine section holds an open question that names the tool
- **THEN** the check keeps the verdict `covers`

#### Scenario: A common word for a name
- **WHEN** the body says "Just add the file." and the tool is `casey/just`
- **THEN** the check keeps the verdict `covers`
- **AND** a body that says "Run `just` for the build." gives the verdict `in-use`

### Requirement: The job drops an in-use flag that the text does not back
The job SHALL give `in-use` via `item_names_tool` when `title` or `_person_text(body)` names the tool URL repository/package name or `reply.tool_name`, even when `in_use` is false. If `in_use` is true and the title and the body name no tool of the reply, the job SHALL drop the flag, keep the verdict of the reply, and write the check, unless the inventory holds the tool.

#### Scenario: The model gives no flag
- **WHEN** the body names the tool, the reply holds `in_use` false, and the inventory does not hold the tool
- **THEN** the check gets the verdict `in-use` via `item_names_tool`, while unnamed tools keep `covers`

#### Scenario: The text does not name the tool
- **WHEN** the reply holds `in_use` true, the title and the body name no tool of the reply, and the inventory does not hold the tool
- **THEN** the check keeps the verdict `covers`, and refine asks its question

### Requirement: The model cannot give a verdict that the job sets
The job SHALL give a reply with the verdict `rejected`, `in-use` or `not-applicable` one more turn. The message SHALL say that the job sets the verdict, and name the keys `adr` and `in_use`. The job SHALL refuse a second reply with one of these verdicts. A refused reply SHALL skip its item with a named reason and write no check for it.

#### Scenario: A natural reply with in-use
- **WHEN** the model first gives the verdict `in-use`, and then gives `covers` with `in_use` true
- **THEN** the check is written with the verdict `in-use`, and the item is not skipped

#### Scenario: A second reply with a verdict of the job
- **WHEN** the model gives the verdict `rejected` twice
- **THEN** the item is skipped with the reason that the job sets that verdict, and no check is written for it

### Requirement: A round records the coverage of the check
The Service row SHALL record, once in each round and before the round writes, the gauge `devops_cli_roadmap_alternatives_unchecked_items` and the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds`, with the attribute `repo`. The first counts the items that the check can take (open, Status New or Ready, trusted author) with no check, also one in the retry delay. The second is the age of the oldest check of these items. No other path SHALL record them.

#### Scenario: Six items with no check
- **WHEN** a round finds 10 items that the check can take, 4 of them with a check, and one of the other 6 failed 1 day ago
- **THEN** the gauge `devops_cli_roadmap_alternatives_unchecked_items` records 6 for the repository

#### Scenario: An item that the check cannot take
- **WHEN** an item with no check is In Progress, and another with no check is from an author with no write access
- **THEN** the gauge does not count either of them

#### Scenario: The oldest check is 72 hours old
- **WHEN** the oldest check of the items was written 72 hours before the round
- **THEN** the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds` records 259200

#### Scenario: No item has a check
- **WHEN** no item that the check can take has a check
- **THEN** the gauge of the unchecked items records the count, and the gauge of the age records no point

#### Scenario: A round with nothing to check
- **WHEN** every item that the check can take has a current check
- **THEN** the row records the unchecked gauge 0 and the age gauge, and the model gets no request

#### Scenario: A path that is not the Service row
- **WHEN** the command runs with `--item 7`, with no `--confirm`, with `--confirm`, or on a repository where the check is off
- **THEN** neither gauge has a point

### Requirement: Each written check observes its searches
For each check that it writes, the job SHALL observe the histogram `devops_cli_roadmap_alternatives_searches` once, with the attribute `verdict` and the number of searches that a provider answered for the check. A skip-class check SHALL observe 0. The job SHALL observe nothing for a failed check, for a check skipped because a person changed the body, and for a plan that it does not apply.

#### Scenario: A check that searched three times
- **WHEN** the job writes a check with the verdict `none` after 3 answered searches
- **THEN** the histogram has the point `{verdict="none"}` with the value 3

#### Scenario: A skip-class check
- **WHEN** the job writes the check of an item titled `docs(roadmap): a change`
- **THEN** the histogram has the point `{verdict="not-applicable"}` with the value 0

#### Scenario: A check that is not written
- **WHEN** a check fails, a person changes the body between the read and the write, or a run only plans
- **THEN** the histogram has no point for that item

### Requirement: The check is off without a public repository and a search provider
The check SHALL be off when the repository is private, when its visibility cannot be read, or when no search provider is configured. The plan SHALL say why, and the run SHALL make no model call, no search and no write.

#### Scenario: A private repository
- **WHEN** the repository is private
- **THEN** the plan says that the check is off because the repository is private, and no search runs

#### Scenario: No search provider
- **WHEN** the repository is public and no search provider is configured
- **THEN** the plan says that no search provider is configured, and no search runs

### Requirement: An alternatives round writes each check when the check is done
An alternatives round SHALL write the body block, the record and the comment of check N before check N+1 starts. A kill of the worker SHALL lose at most the check in progress.

#### Scenario: Kill in item 3 of 5
- **WHEN** a round selects 5 items and the model call of the third item raises a `BaseException` that no handler catches
- **THEN** checks 1 and 2 have their body block, record and comment, and the other items have none

### Requirement: A rate limit ends an alternatives round and keeps the written checks
An alternatives round SHALL end when a write fails with a GitHub rate limit. It SHALL keep the checks that it wrote and SHALL NOT check the items after the failed one.

#### Scenario: Rate limit in check 2
- **WHEN** the write of the body of item 2 of 5 fails with a rate-limit error
- **THEN** the round raises the error, item 1 keeps its written check, and the model gets no request for items 3, 4 and 5

### Requirement: An alternatives plan writes nothing
`devops roadmap alternatives --plan` SHALL make no write to the roadmap store.

#### Scenario: Plan only
- **WHEN** the command runs with `--plan` on 3 items that have no check
- **THEN** the store receives no write

### Requirement: Only an answered search counts as a search
A search SHALL count as a search of the check only when a search provider answered it, with results or with no result. A search that no provider answered, and a query that the guard refused, SHALL NOT count. Every call of `search_web` SHALL count toward the limit `CONST_ROADMAP_ALTERNATIVES_MAX_SEARCHES`, whether it was answered or not. The text that the tool answers to the model SHALL not change.

#### Scenario: Every search fails
- **WHEN** no provider answers, and the model searches once and then gives the verdict `none` twice
- **THEN** the item is skipped with the reason that the reply gives a verdict with no answered search, its job record names the class `RefusedReply`, and nothing is written to its body or its comments

#### Scenario: A search fails and a later search is answered
- **WHEN** the first search of a run fails, the model searches again, a provider answers, and the model gives the verdict `none`
- **THEN** the check is written, and it lists the one answered search

#### Scenario: A search that answered with no result
- **WHEN** a provider answers a search with no result and the model gives the verdict `none`
- **THEN** the check is written, and it lists the query with `results: 0`

#### Scenario: Failed searches use the limit
- **WHEN** no provider answers and the model calls `search_web` one time more than the limit
- **THEN** the tool sends one request for each call up to the limit, answers the last call that the limit is reached, and records no search

### Requirement: A check writes its block and its marks with one request
With `--confirm`, a check SHALL write the new body with the job's block, and the marks of the job record, with one `PATCH` of the issue, and its comment, when it posts one, as a separate request after it. A stop of the Service after the write SHALL leave the block and `alternatives.checked_at` together. The dry-run plan SHALL list no separate write of the body, and SHALL list the comment with its condition.

#### Scenario: A stop after the write of a check
- **WHEN** a check writes the block and the Service stops right after the write
- **THEN** the body holds the block, the job record holds `alternatives.checked_at`, and the next selection does not take the item

#### Scenario: The requests of one check
- **WHEN** `--confirm` writes one check with a first result or a changed result
- **THEN** the run makes one write of the issue and one comment, and no label changes

#### Scenario: The requests of a recheck with the same result
- **WHEN** `--confirm` writes a recheck with the verdict and the tool of the record
- **THEN** the run makes one write of the issue and no comment, and no label changes

#### Scenario: The dry-run plan of a check
- **WHEN** `devops roadmap alternatives --dry-run --item 7` plans the writes
- **THEN** the plan lists one read of issue 7, one `PATCH` for the body with the marks, and the comment with the condition that the item is no skip class and that the check is a first one or that its verdict or its tool differs from the record

### Requirement: The check reads the tools in use
Once for a run that checks an item of no skip class, the check SHALL read the SPDX SBOM that the dependency graph of the repository exports, with one request. When the run has a clone, the check SHALL also read the files under `roadmap.alternatives.inventory_paths` of the clone. A dependency graph that is off SHALL give an empty SBOM and no error.

#### Scenario: A run of skip-class items
- **WHEN** every selected item is a skip class
- **THEN** the run reads no SBOM

#### Scenario: Two items
- **WHEN** the run checks two items of no skip class
- **THEN** it reads the SBOM once

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run`
- **THEN** its output lists the `gh` command of the SBOM read and the URL of the deps.dev read, each with its condition

### Requirement: A tool in use gives in-use with no proposal
When no ADR gave `rejected`, the job SHALL give `in-use` to a check whose reply gives `covers` or `partly` for a tool that the inventory holds: the SBOM holds its repository or package, the deployed files name it as a whole word in any case, or the SBOM holds a package that deps.dev links to its GitHub project as the source. The job SHALL ask deps.dev only when the SBOM holds a package. The block of the check SHALL say that the repository already uses the tool.

#### Scenario: A package of the SBOM
- **WHEN** the SBOM holds `pkg:pypi/mcp@2.3.0` and the reply gives `covers` for `https://pypi.org/project/MCP`
- **THEN** the check has the verdict `in-use`, its block says "The repository already uses this tool.", and its comment does not

#### Scenario: An action with a path
- **WHEN** the SBOM holds `pkg:githubactions/github/codeql-action/init` and the reply gives `covers` for `https://github.com/github/codeql-action`
- **THEN** the check has the verdict `in-use`

#### Scenario: A deployed service
- **WHEN** a file under `k8s` of the clone says `image: ghcr.io/berriai/LiteLLM:main`, a file under `docs` names Velero, and a file under `tf` says `trivyscan`
- **THEN** a reply for `https://github.com/BerriAI/litellm` gives `in-use`, and replies for `velero-io/velero` and `aquasecurity/trivy` keep `covers`

#### Scenario: A package that deps.dev links
- **WHEN** the SBOM holds `pkg:pypi/mcp@2.3.0`, deps.dev links the PyPI package `mcp` to `github.com/modelcontextprotocol/python-sdk`, and the reply gives `covers` for that repository
- **THEN** the check has the verdict `in-use` after one deps.dev read

#### Scenario: An empty SBOM
- **WHEN** the SBOM holds no package and the reply gives `covers` for a tool that the deployed files do not name
- **THEN** the check keeps `covers` and sends no deps.dev request

#### Scenario: The census
- **WHEN** a test replays the 97 `covers` and `partly` checks of the census of 2026-11-11 over the SBOM, the `deps.dev` links, and the structured deployed reference lines recorded at `3a671b50b`
- **THEN** at least 40 of the 40 target tools give `in-use`

### Requirement: A failed read of deps.dev skips the item
If the read of deps.dev for the tool of a reply fails, the job SHALL skip the item with a named reason, record the failure in its job record and write no check for it.

#### Scenario: deps.dev answers 502
- **WHEN** the SBOM holds a package, the tool of the reply is in no source, and deps.dev answers 502
- **THEN** the run writes no check for the item and records `alternatives.failed_error` `HTTPStatusError`

### Requirement: A check records the canonical id of its tool and the hash of its ADRs
A written check SHALL record `alternatives.tool_id` and `alternatives.adr_hash`. The id SHALL be `github.com/<owner>/<name>` in lower case for the GitHub project of the tool, which a PyPI tool takes from the source URL of its PyPI record, else `pkg:pypi/<name>` with the canonical name of `packaging`, else the tool URL. The hash SHALL cover the ADR entries that the model saw.

#### Scenario: A PyPI package with a source
- **WHEN** the PyPI record of `pydantic-ai-slim` names the `Source` `https://github.com/Pydantic/Pydantic-AI`
- **THEN** the id of the tool is `github.com/pydantic/pydantic-ai`

#### Scenario: A PyPI package with no GitHub source
- **WHEN** the tool is `https://pypi.org/project/Markdown_It.py` and its record names no GitHub project
- **THEN** the id of the tool is `pkg:pypi/markdown-it-py`

#### Scenario: The census
- **WHEN** a test maps the 88 tool strings of the 330 blocks of the census
- **THEN** they give at most 81 ids

#### Scenario: The record
- **WHEN** a run with `--confirm` writes a check of `https://pypi.org/project/gidgethub`, whose source is `gidgethub/gidgethub`
- **THEN** the job record holds the id `github.com/gidgethub/gidgethub` and the hash of the ADRs that the model saw

### Requirement: A change of the ADRs makes a check due
The check SHALL take an item of no skip class whose check is current when its recorded `alternatives.adr_hash` differs from the hash of the ADRs at HEAD, or when its check recorded none, in the order of the items whose check is old. It SHALL NOT take a skip-class item for that reason.

#### Scenario: Another ADR hash
- **WHEN** four items were checked 2 days ago with unchanged bodies: one with the hash at HEAD, one with another hash, one with no hash, and one skip-class item with no hash
- **THEN** the run takes the items with another hash and with no hash, and leaves the other two current

### Requirement: Refusal reason code on the result line
The alternatives job SHALL write a stable reason code of a refused reply in the `reason` field of its result line.

#### Scenario: A refused reply names its reason code
- **WHEN** the job refuses a reply whose reason is the message `alternatives_reason_no_search`
- **THEN** the result line holds `result=refused` and `reason=no_search`

### Requirement: Last refusal code in the job record
The alternatives job SHALL keep the reason code of the last refused reply in the item's job record.

#### Scenario: A refusal writes its code beside the error class
- **WHEN** the job refuses a reply with the reason code `no_search`
- **THEN** the job record holds `alternatives.failed_reason=no_search` and keeps `alternatives.failed_error=RefusedReply`

### Requirement: One return for a fixable refusal
The alternatives job SHALL send a fixable refusal back to the model exactly once, with the reason, when the point's mode is `on`.

#### Scenario: A form refusal returns once and a valid reply records a verdict
- **WHEN** the mode of `alternatives.reply_fixable` is `on`, the reply is refused with the form code `no_tool`, and the job record holds no earlier refusal with that code
- **THEN** the rule gives the band `review`, `output_check` sends the reason back once, and a valid second reply records a verdict

### Requirement: No return for a repeated reason
The alternatives job MUST NOT send a refusal back when its reason code equals the code in the item's job record.

#### Scenario: The same reason code twice
- **WHEN** the reply is refused with a code that the item's job record already holds
- **THEN** the rule gives the band `continue`, the job makes no second model call and sets the next try 3 days later

### Requirement: 3-day wait for a not-fixable refusal
The alternatives job SHALL keep the 3-day wait for a refusal whose reason is not a schema or form error.

#### Scenario: A timeout reason waits 3 days
- **WHEN** the run stops on `UsageLimitExceeded`, or the reply is cut by the output limit
- **THEN** the code is not fixable, the rule gives the band `continue`, the job makes no second model call and sets the next try 3 days later

### Requirement: Return inside the attempt budget
The alternatives job MUST keep the one return inside the 10 searches and 30 fact reads of the attempt.

#### Scenario: The return stops at the budget
- **WHEN** the job makes the one return after a fixable refusal and the model calls `search_web` past the 10th search
- **THEN** the tool answers the call as text with no search, and the attempt reports at most 10 searches and 30 fact reads

### Requirement: Rule-only point with its table in the cuts file
The `alternatives.reply_fixable` point SHALL resolve with a rule and MUST read its fixable code table from its cuts file, not from a constant.

#### Scenario: The settings load accepts the point in shadow
- **WHEN** `roadmap.decisions` sets `alternatives.reply_fixable` to `shadow`
- **THEN** the settings load, and the cuts file of the point holds the fixable code table

### Requirement: Shadow mode records the band only
The `alternatives.reply_fixable` decision point SHALL run in mode `shadow` and record its band with no change to the job behavior.

#### Scenario: Shadow records a band and keeps the 3-day wait
- **WHEN** the mode of `alternatives.reply_fixable` is `shadow` and the reply is a fixable refusal
- **THEN** the result line holds the band `review` and the job makes no second model call and sets the next try 3 days later

#### Scenario: Shadow keeps the off-path return on a repeated fixable code
- **WHEN** `alternatives.reply_fixable` runs in mode `shadow` with `earlier_code` equal to `job_verdict`, `no_search`, or `skip_only`
- **THEN** the job executes the one return as in mode `off`, records `band` as `continue` when the second reply is also refused, and in mode `on` executes zero returns

### Requirement: The comment shows every source
The folded block of the comment SHALL show every source of the reply, and SHALL leave none out.

#### Scenario: More than five sources
- **WHEN** the reply cites eight sources that the tools returned
- **THEN** the folded block shows all eight, no source is outside the block, and the comment has no line that counts sources left out

### Requirement: A chosen option wins over a not-chosen phrase

A chosen or adopted option that names the tool SHALL win over a `not chosen` or `not adopted`
phrase in the same option, so the ADR rejects no tool that it adopted.

#### Scenario: An option holds both markers

- **WHEN** an option names a tool and holds both `chosen` and `not chosen`
- **THEN** the job confirms no rejection of that tool

### Requirement: A job comment is not a reply

The request SHALL leave out every trusted comment that holds a marker of
`CONST_ROADMAP_JOB_COMMENT_MARKERS`, after the selection of the comments that follow the job's last
comment and before the cap of `CONST_ROADMAP_REFINE_MAX_REPLIES`. A comment of a person SHALL stay.

#### Scenario: An intake reason comment

- **WHEN** an item holds an intake reason comment and one person reply, and the job left no comment
- **THEN** the `replies` of the request hold only the person reply

#### Scenario: A refine comment after a check

- **WHEN** a check runs again after a refine comment
- **THEN** the `replies` of the request do not hold the refine comment

#### Scenario: A person reply after a check

- **WHEN** a person replies after the last alternatives comment
- **THEN** the `replies` of the request hold the person reply

### Requirement: The block holds the result of the check
The block SHALL hold the current result of the check: the date, the verdict, the skip class, the basis of a verdict of the job, the tool line, the model's reason, and what the tool covers and lacks. The prompt SHALL ask for a brief reply. The job SHALL refuse a reply with no reason, SHALL refuse no reply for its length and SHALL cut no text of it. No line of the comment of a check SHALL be a line of its block.

#### Scenario: A block
- **WHEN** a check ends with a covering tool
- **THEN** the block names the verdict, the tool, its URL, its license, its last push and its maintained state on one line, the reason, and the lists of covers and lacks

#### Scenario: A reply with no reason
- **WHEN** the model replies with no reason
- **THEN** the reply fails the schema of the output and the model is asked again

#### Scenario: A reply longer than the prompt asks
- **WHEN** the model replies with a reason of six sentences and five long items in `lacks`
- **THEN** the model gets no request to write the reply again, and the block holds the whole reason and each item

#### Scenario: The block and the comment of one check
- **WHEN** one check with the verdict `covers`, `partly`, `rejected`, `in-use` or `none` builds its block and its comment
- **THEN** no line of the comment other than the marker is a line of the block

### Requirement: Job comments in alternatives request
The alternatives request SHALL keep comments of other roadmap jobs in a separate `job_comments` list, labeled with the name of each job. It SHALL NOT put job comments in `replies`.

#### Scenario: An intake reason reaches the request
- **WHEN** the item has an intake reason comment and the alternatives request is built
- **THEN** the request holds the comment in `job_comments` with job `intake`.

#### Scenario: A person reply and a job comment on one item
- **WHEN** the item has one person reply and one intake reason comment
- **THEN** the `replies` list holds only the person reply and the `job_comments` list holds only the intake reason comment.

### Requirement: Comment window for alternatives
The alternatives request SHALL show the newest comments whole, SHALL give one index line for each older comment, and SHALL name `read_comment` when comments do not all fit.

#### Scenario: Comments exceed token room
- **WHEN** the comments of the item exceed the token room of the alternatives request
- **THEN** the newest comment is whole, each older comment has an index line, and the request names `read_comment`.

### Requirement: Read a job comment in full
The `read_comment` tool of alternatives SHALL return the whole text of a job comment when given its number.

#### Scenario: Model reads an indexed job comment
- **WHEN** the model calls `read_comment` with the number of an older job comment
- **THEN** the tool returns the whole text of that comment.

### Requirement: A failed check logs its answered searches and its returns
The alternatives job SHALL keep in each failure of an agent run the number of searches that a provider answered before the failure, and the number of times that the run sent a refused reply back to the model. It SHALL write the two numbers in the `searches` and `returns` fields of the result line of the failure. A search that no provider answered and a refused query SHALL NOT count. A skip-class failure SHALL log 0 for both.

#### Scenario: A refused reply after two answered searches
- **WHEN** the job refuses a reply for reason `url` after the run made two answered searches
- **THEN** the failure holds the count 2, and the result line holds `result=refused`, `reason=url` and `searches=2`

#### Scenario: One answered and one unanswered search
- **WHEN** no provider answers the first search of a run, a provider answers the second, and the job refuses the reply
- **THEN** the result line holds `searches=1`

#### Scenario: A run that stopped after a search
- **WHEN** the run makes one answered search and then stops at its usage limit
- **THEN** the result line holds `result=refused`, `reason=timeout` and `searches=1`

#### Scenario: Each other failure after a search
- **WHEN** the run makes one answered search, and then its model call fails, the item body holds an unpaired marker, or the read of the tools in use fails
- **THEN** the result line holds `searches=1`

#### Scenario: A refusal after a return
- **WHEN** the job sends a `not-applicable` reply back to the model, and then refuses the next reply for reason `url`
- **THEN** the result line holds `result=refused`, `reason=url` and `returns=1`

### Requirement: A url refusal logs each refused URL
When the alternatives job refuses a reply for reason `url`, it SHALL log one WARNING for each source URL of the reply that no tool of the run returned, with the item number, the reason code `url` and the URL. It SHALL log no such line for a source that a tool returned, or for a refusal for another reason.

#### Scenario: A reply cites two URLs that no tool returned
- **WHEN** a reply of item #1 cites a search result, `https://example.com/tool` and `https://example.com/other`, and no tool returned the last two
- **THEN** the log holds two WARNING lines with `#1` and `url`, one for each of the two URLs, and no line names the search result

#### Scenario: A tool with no facts
- **WHEN** the job refuses a `covers` reply for reason `no_facts`
- **THEN** the log holds no WARNING line for reason `url`

### Requirement: A link in a fetched page is not a source
The alternatives job SHALL accept the source URL of a page that `fetch_page` read as a source of the reply. It SHALL refuse a reply for reason `url` when the reply cites a link from the text of that page and no tool returned that link. It SHALL also refuse a reply that cites a URL that the item names when no search returned it and no tool read it. It SHALL log each refused URL.

#### Scenario: A reply cites a link of a fetched README
- **WHEN** the run searches, fetches the repository page that the search returned, and the reply cites a link from the text of that page that no search returned
- **THEN** the plan holds no check, its failure has the reason code `url`, and the WARNING line names the link

#### Scenario: A reply cites the page that the run fetched
- **WHEN** the run fetches a page that the item names, and the reply cites that page with a trailing slash
- **THEN** the plan holds one check and no failure with the reason code `url`

#### Scenario: A reply cites a URL of the item that no tool read
- **WHEN** the item body names a page, no search returned it, the run does not fetch it, and the reply cites it
- **THEN** the plan holds no check, and its failure has the reason code `url`

### Requirement: A marker bounds a block only as an HTML block
A check SHALL treat a marker as a block boundary only where CommonMark parses it as an HTML block of its own. A marker on the last line of a comment or a declaration SHALL be a boundary too. So SHALL a marker line in an HTML block that only a blank line ends, if it starts the job blocks at the end. Each other marker that a person writes SHALL stay their text. The check SHALL add its block at the end of a body with no such pair. A boundary marker with no partner SHALL stop the write.

#### Scenario: The body quotes both markers
- **WHEN** a body quotes the alternatives start marker and the alternatives end marker in code spans, with the word to between them
- **AND** the body holds no alternatives block
- **THEN** the check writes its block at the end of the body
- **AND** the quoted sentence still reads the start marker, to, and the end marker in code spans

#### Scenario: The check replaces a real block
- **WHEN** the body holds an alternatives block whose start marker and end marker are each an HTML block on a line of its own
- **THEN** the check replaces that block and keeps every character outside it unchanged

#### Scenario: A person opens a comment above the block
- **WHEN** the body holds an alternatives block, and a person opens an HTML comment above it and does not close it
- **AND** the check runs three times on the item
- **THEN** the start marker ends the comment and bounds the block
- **AND** the first write replaces the block in place
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person opens a declaration above the block
- **WHEN** the body holds an alternatives block, and a person writes `<!DOCTYPE html` above it with no `>`
- **THEN** the start marker ends the declaration and bounds the block

#### Scenario: A person removes the blank line above the block
- **WHEN** the body holds an alternatives block, and a person puts a `<details>` part or `<div>x</div>` directly above it
- **AND** the check runs three times on the item
- **THEN** the first write adds a blank line after the text of the person and replaces the block in place
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person writes a lone start marker in a div block
- **WHEN** a body holds no alternatives block, and a person writes the start marker of the check in a `<div>` block
- **THEN** the check writes its block at the end of the body and keeps each line of the `<div>` block

### Requirement: A check keeps its block readable after an open block
The check SHALL close a code fence or an HTML block that its own text leaves open, before its end marker. When the body ends in an open code fence or HTML block where the check adds its block, the check SHALL close that block on a line of its own before the start marker. The check SHALL record as `alternatives.body_hash` the hash of the body that it writes, so the next run finds one block and reads the item as unchanged.

#### Scenario: The text of a person leaves a code fence open
- **WHEN** the body of a person ends in a code fence that it does not close, and the check runs three times on the item
- **THEN** the first write adds the close of the fence on a line of its own before the block
- **AND** the text of the person stays at the start of the body
- **AND** after each run the body holds one block that a read finds, and only the first run checks the item

#### Scenario: The text of a person leaves a pre block open
- **WHEN** the body of a person ends in a `<pre>` HTML block that it does not close, and the check runs three times on the item
- **THEN** the first write adds `</pre>` on a line of its own before the block, and after each run the body holds one block and only the first run checks the item

#### Scenario: The reason of the model opens a code fence
- **WHEN** the reason in the reply of the model opens a code fence and does not close it, and the check runs three times on the item
- **THEN** after each run the body holds one block that a read finds, and only the first run checks the item

### Requirement: A check replaces its block in a block that a person leaves open
A fenced code block or an HTML block that no close ends runs to the end of the body. The check SHALL read the job blocks at the end of such a block as its end. The check SHALL close the open block on a line of its own before the first of these blocks. The check SHALL replace its block in place. A refine section that the open block holds SHALL stay a section that a read finds. Each other job block marker in the open block SHALL stay the text of the person.

#### Scenario: A person opens a code fence above the block
- **WHEN** the body holds an alternatives block, and a person opens a code fence above it and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write adds the close of the fence on a line of its own before the start marker
- **AND** the first write replaces the block in place
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person opens a pre block above the block
- **WHEN** the body holds an alternatives block, and a person opens a `<pre>` block above it and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write adds `</pre>` on a line of its own before the start marker, and after each run the body holds one block

#### Scenario: A refine section comes first in the open block
- **WHEN** a person opens a code fence above a refine section that an alternatives block follows, and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write adds the close of the fence before the refine start marker, and the refine section stays before the block
- **AND** after each run the body holds one block, and only the first run checks the item

#### Scenario: A person quotes a block of the check in an open fence above the block
- **WHEN** a person quotes a block of the check in a code fence above the block of the check
- **AND** the person writes more text in the fence and does not close it
- **AND** the check runs three times on the item
- **THEN** the first write closes the fence before the block of the check and replaces that block in place
- **AND** the quote keeps each of its lines, and only the first run checks the item

#### Scenario: A person quotes one marker in an open fence
- **WHEN** a person quotes the start marker of the check in a code fence that they do not close
- **AND** the body holds no block of the check
- **AND** the check runs three times on the item
- **THEN** the first write closes the fence at the end of the body and adds the block after it
- **AND** the quote keeps each of its lines, and only the first run checks the item

<<<<<<< HEAD

### Requirement: ADR rejection ignores link targets
`rejects()` SHALL ignore Markdown link targets when matching a tool name in an ADR.

#### Scenario: A repository named only in an issue link
- **WHEN** `rejects()` inspects ADR 0014 with `<owner>/devops-cli` and `devops-cli`
- **THEN** `rejects()` returns `False`

### Requirement: Modifiers, prepositional objects, and methods do not reject
`rejects()` SHALL NOT match a bare tool name that only modifies a different head noun, follows a preposition such as `through`, or names the object of a packaging method such as `bundling`.

#### Scenario: A Kubernetes Lease qualifier
- **WHEN** `rejects()` inspects ADR 0021 with `kubernetes/kubernetes` and `kubernetes`
- **THEN** `rejects()` returns `False`

#### Scenario: An instrument after through and a CLI qualifier
- **WHEN** `rejects()` inspects ADR 0006 with `cli/cli` and `gh`
- **THEN** `rejects()` returns `False`

#### Scenario: Bundling CodeQL CLI is a method
- **WHEN** `rejects()` inspects ADR 0005 with `github/codeql` and `CodeQL`
- **THEN** `rejects()` returns `False`

### Requirement: Genuine path rejection precedes inventory while own repository gives in-use
The verdict check SHALL return `in-use` for the item's own repository first, SHALL confirm precise ADR rejections before testing the inventory, and SHALL then test the inventory.

#### Scenario: Own repository is in-use even when an ADR is cited
- **WHEN** `validate_reply` checks an item in `<owner>/devops-cli` with ADR 0014 cited for `https://github.com/<owner>/devops-cli`
- **THEN** the verdict is `in-use`

#### Scenario: Genuine ADR 0018 rejection stays ahead of inventory
- **WHEN** `validate_reply` checks an item with ADR 0018 cited for `bubblewrap` and an inventory containing `bubblewrap`
- **THEN** the verdict is `rejected`

### Requirement: Standard library of a used language counts as in-use

`Inventory.uses` MUST return `True` when a tool's upstream project is the standard library of a language signaled either by a package PURL type in the repository SBOM or by a deployed file suffix under `config.inventory_paths`, without calling `deps.dev`. Third-party packages in that ecosystem MUST NOT match through this rule, and a repository with no matching package PURL or deployed suffix MUST NOT mark the standard library as in use.

#### Scenario: Standard library of a used language gets in-use
- **WHEN** the repository SBOM holds `pkg:pypi/httpx` and the model proposes `https://github.com/python/cpython` (`covers` or `partly`)
- **THEN** `Inventory.uses` returns `True` without calling `deps.dev` and the verdict becomes `in-use`

#### Scenario: Standard library gets in-use from a deployed suffix with empty SBOM
- **WHEN** the repository SBOM is empty, a deployed path holds a `.py` file, and the model proposes `https://github.com/python/cpython`
- **THEN** `Inventory.uses` returns `True` without calling `deps.dev` and the verdict becomes `in-use`

#### Scenario: Third-party tool keeps covers
- **WHEN** the repository SBOM holds only `pkg:pypi/httpx` and the model proposes `https://github.com/sqlalchemy/sqlalchemy` as `covers`
- **THEN** the standard library rule does not match and the verdict stays `covers`

#### Scenario: No standard-library rule without a language signal
- **WHEN** the repository SBOM is empty, no deployed path has a matching suffix, and the model proposes `https://github.com/python/cpython` as `covers`
- **THEN** `Inventory.uses` returns `False` and the verdict stays `covers`
>>>>>>> 50e1865e0 (fix(roadmap): mark a used language's stdlib as in-use (#6347))

### Requirement: Rule queries come from the item body
The reference step SHALL build its queries from the code spans, the import lines and the package names of the item body, and SHALL add at most 3 `reference_queries` from the same model reply. The step SHALL take a rule query and a query of the model in turn. A query SHALL be plain words with no colon and no quote, and SHALL pass the query guard of the web search before it reaches a provider.

#### Scenario: A body with an import line and a code span
- **WHEN** the body holds `from pydantic_ai import Agent` and the code span `pydantic-ai`, and the fake reply holds 4 `reference_queries`
- **THEN** the store receives 3 code search queries that hold `from pydantic_ai import Agent` and `pydantic-ai`, and the model receives no request after its reply

#### Scenario: A code span that names a search qualifier
- **WHEN** the body holds the code span `repo:example/closed "token"`
- **THEN** the query is `repo example/closed token`

#### Scenario: A query that the guard refuses
- **WHEN** the body holds the code spans `mail ops@example.com` and `pydantic-ai`
- **THEN** the step sends the query `pydantic-ai` only, and the counter has a point with the provider `step` and the result `refused`

#### Scenario: A URL that the URL parser refuses
- **WHEN** the body holds the text `https://[cluster-ip]:6443/healthz`
- **THEN** the text names no URL, the step runs, and the check writes the verdict of the item

### Requirement: The step bounds its searches, its fact reads and its time
The step SHALL send at most 3 code searches and 15 fact reads for each item, and SHALL make no generative call of its own. One search SHALL be one request. The step SHALL stop after 120 s, and the check SHALL still write the verdict of the item.

#### Scenario: More queries than the limit
- **WHEN** the rule queries give 5 code searches for one item
- **THEN** the store records 3 code search requests and no fourth

#### Scenario: More candidates than the fact reads
- **WHEN** 3 code searches give 15 repositories that pass each gate
- **THEN** the step sends 15 fact reads in all and keeps 3 permalinks

#### Scenario: A provider that does not answer
- **WHEN** a fake provider holds a request open past the time bound of the step
- **THEN** the step stops with no link, the check writes the verdict, and no error stops the run

#### Scenario: A short page that links a next page
- **WHEN** GitHub answers a code search with one file and a link to a next page
- **THEN** the fake GitHub session records one request for that search

### Requirement: GitHub search is the default provider
The step SHALL search code with `GET /search/code` and repositories with `GET /search/repositories`, through the paced GitHub session, at no more than 10 and 30 requests a minute. The step SHALL use these two GitHub providers only for a private repository.

#### Scenario: The provider list of a public repository
- **WHEN** the step runs on a public repository with no optional server
- **THEN** the fake GitHub session records one `/search/code` request and one `/search/repositories` request and no other request to GitHub, and the provider list holds `github-code` and `github-repository` only

#### Scenario: A private repository
- **WHEN** the provider list is built for a private repository and an optional provider is configured
- **THEN** the provider list holds the 2 GitHub providers, and the optional provider gets no connection

### Requirement: A down optional provider does not stop the check
The step SHALL drop an optional provider whose server refuses the connection at the start of a run, and the check SHALL still write the verdict of the item. An optional MCP toolset SHALL make one connection attempt. An optional provider that fails at a search SHALL leave the run, and its query SHALL go to the GitHub code search inside the 3 code searches.

#### Scenario: The optional server is down at start
- **WHEN** the MCP server of `roadmap.alternatives.references_mcp_url` refuses the connection at the start
- **THEN** the provider list holds the 2 GitHub providers, the check writes the verdict of the item, and the run ends with no error

#### Scenario: The optional server answers
- **WHEN** the search tool of the server gives an answer with two links to files on GitHub
- **THEN** the provider `mcp-code` gives two code hits, each with its repository and its path

#### Scenario: The tool listing answers with an error
- **WHEN** the server answers `tools/list` with an error, or does not answer in the bound of a tool call
- **THEN** the provider raises the unavailable error, and the provider list holds the 2 GitHub providers

#### Scenario: A call of the optional provider fails
- **WHEN** the second query of an item goes to the optional provider and its call fails
- **THEN** the same query goes to the GitHub code search, the item sends no more than 3 code searches, and the next item sends the optional provider no query

### Requirement: The gates drop an unusable hit
The step SHALL keep a hit only when it is a code hit and its repository is public, not archived, not a fork, pushed within 365 days, OSI-licensed, not this repository and not linked already in the item.

#### Scenario: An archived repository
- **WHEN** a code hit names a repository whose `archived` field is true
- **THEN** the step drops the hit and reads no head commit of that repository

#### Scenario: A hit that costs no read
- **WHEN** the code hits name this repository, a repository that the item links, and a Markdown file
- **THEN** the step sends no repository search and no fact read

#### Scenario: A source file with a plain-text media type
- **WHEN** a code hit names the file `src/agent.c`
- **THEN** the hit is a code hit, and the step links it

#### Scenario: A path with a dot segment
- **WHEN** a code hit names the path `src/../agent.py`
- **THEN** the step drops the hit and sends no read for it

### Requirement: The step ranks the candidates
The step SHALL rank the candidates by the sum of the logarithm of their stars, the logarithm of their deps.dev direct dependents, the number of PyPI packages of the SBOM whose source they are, and 1 for the tests they hold.

#### Scenario: Two candidates with the same stars
- **WHEN** two candidates have the same star count and one holds tests
- **THEN** the candidate with tests ranks first

### Requirement: A permalink is verified at the head SHA
The step SHALL render each permalink with `render_permalink` and SHALL keep it only when `repository_file` answered its path at the head SHA of its repository, and SHALL keep at most 3. The line of a link SHALL count line feeds only, as GitHub counts the lines of a file.

#### Scenario: A path that the head SHA does not hold
- **WHEN** the fake store raises `GitHubFileNotFoundError` for the path of a candidate at the head SHA
- **THEN** the step drops that permalink and keeps the other verified ones

#### Scenario: A file with a form feed
- **WHEN** the first line of a file holds a form feed and the second line holds the query
- **THEN** the permalink starts at line 2

### Requirement: The references setting holds off, plan and on
The setting `roadmap.alternatives.references` SHALL hold `off`, `plan` or `on`, and SHALL default to `plan`. Mode `off` SHALL run no step. Mode `plan` SHALL write the verified links to the log and add the counter points only, and SHALL change no issue text and no job record. Mode `on` SHALL write the verified links in the block and in the comment, and SHALL record them in `alternatives.refs` of the job record.

#### Scenario: The default setting
- **WHEN** the setting is not set
- **THEN** the loader gives `plan`, and a value outside the three is refused

#### Scenario: A plan run that verifies two permalinks
- **WHEN** the setting is `plan` and the step verifies 2 permalinks
- **THEN** the log holds the 2 permalinks, the counter has 2 points with the result `verified`, and the fake store records no write

#### Scenario: Three verified permalinks
- **WHEN** the setting is `on` and the step verifies 3 permalinks
- **THEN** the block, the comment and `alternatives.refs` hold the 3 permalinks of the form `https://github.com/<owner>/<repo>/blob/<sha>/<path>#L<a>-L<b>`

### Requirement: Official documentation comes from the allowlist
The step SHALL accept a documentation hit only when its host is on `CONST_ROADMAP_ALTERNATIVES_REFERENCE_DOC_DOMAINS`, its URL is `https`, and one request of its page through the HTTP entry at the public egress level answers 200. The request SHALL be for the URL as its source gave it, and SHALL follow no redirect. The step SHALL keep at most 3 documentation links, beside the at most 3 permalinks, and SHALL read at most 3 pages for an item.

#### Scenario: A host that is not on the allowlist
- **WHEN** a documentation hit names `example.com` and the allowlist holds `docs.python.org`
- **THEN** the step drops the hit and sends no request to `example.com`

#### Scenario: The page of a directory
- **WHEN** a source of the check is `https://docs.python.org/3/library/` and the host answers that URL with 200
- **THEN** the step requests the URL with its last slash and keeps the link

#### Scenario: More pages than the page reads
- **WHEN** 6 sources of the check are on the allowlist and no page answers
- **THEN** the step reads 3 pages, and the code candidates keep their fact reads

### Requirement: A check that writes no link keeps the links of an earlier check
The check SHALL write the links of the reference step only in mode `on`, and only when the step ran to its end or found a link. A step that failed or passed its bound, and a step in mode `plan` or `off`, SHALL leave the links of the block and `alternatives.refs` as they are.

#### Scenario: A failed step in mode on
- **WHEN** the setting is `on`, the record of an item holds one permalink, and the code search of the recheck fails
- **THEN** the block and `alternatives.refs` hold that permalink after the write, and the counter gets no new point with the result `linked`

#### Scenario: A recheck in mode plan
- **WHEN** the record of an item holds a permalink and a documentation link, and the setting changes to `plan` or `off`
- **THEN** the block and `alternatives.refs` are the same after the recheck

### Requirement: The reference relevance runs in shadow
The step SHALL register the decision point `brain.reference_relevance` with one Jev question, and SHALL run it in the `shadow` mode so its band changes no rank. The settings SHALL refuse the mode `on` of the point while its cuts hold no fit.

#### Scenario: A review band in shadow
- **WHEN** the fake decision model answers `review` for a candidate in shadow mode
- **THEN** the candidate keeps its fallback rank, and the decision counter has a point with the point `brain.reference_relevance` and the band `review`

### Requirement: The step counts each search by provider and result
The step SHALL add 1 to `devops_cli_brain_references_total` with the provider and the result of each search, and with the provider of each verified link and the result `verified` in mode `plan` or `linked` after the write of mode `on`.

#### Scenario: Two linked references
- **WHEN** the step verifies 2 permalinks of the GitHub code search in mode `on` and the check writes them
- **THEN** the counter has a point with the provider `github-code` and the result `linked`
