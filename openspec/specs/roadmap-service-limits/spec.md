# roadmap-service-limits Specification

## Purpose
Defines when the roadmap Service stops, holds or skips its GitHub work, so a refused identity, a spent hourly budget or a job that fails at each round never makes the Service send requests without bound.

## Requirements

### Requirement: A refused identity stops the Service
When a round fails because GitHub refused the Service's identity, the Service SHALL start no round for any repository or lane, also after a restart, until a person removes its halt record and restarts it, SHALL send no later job of the failed round, and SHALL report the refusal once with one error log line that names the identity.

#### Scenario: A suspended account
- **WHEN** a job fails with `gh: Sorry. Your account was suspended. (HTTP 403)` and triggers keep arriving for every repository
- **THEN** no other job starts, and exactly one error line names the account

#### Scenario: Another failure
- **WHEN** a round fails for a reason that is not a refused identity
- **THEN** the Service starts later rounds as usual

### Requirement: Requests stay under an hourly budget
The Service SHALL check `service.github_requests_per_hour` for each GitHub request where the request is sent, SHALL make a request that the last hour has no room for wait until the window has room, SHALL start no round while the window is full, SHALL run the held triggers as one round for each lane of each repository when the window has room, and SHALL poll no faster than the budget pays for at the measured cost of a round.

#### Scenario: A spent budget
- **WHEN** the requests of the last hour are as many as the budget
- **THEN** a trigger that arrives starts no round until an hour has passed since the oldest of those requests

#### Scenario: A round that would pass the budget
- **WHEN** a round has sent requests up to the budget and sends one more
- **THEN** the request waits until the window has room, and the Service sends no more than the budget in any hour

#### Scenario: A costly round
- **WHEN** the rounds of one poll cost more than the budget pays for at the configured interval
- **THEN** the next poll comes after the longer interval that the budget gives

### Requirement: A job that fails each round is suspended
A roadmap job that failed `service.max_failed_rounds` rounds (default 6) in a row on the same input SHALL NOT run again until its input changes or its retry time comes, and a success SHALL clear its count. The ledger SHALL hold, as the cause of each failed round, the failure class of its error (`failure_class_of`); an error that is not an error of the project SHALL have the class `ci_infra`. The log line that suspends a job SHALL name the cause of each of those rounds.

#### Scenario: Polls after the limit
- **WHEN** a job has failed its limit of rounds and only polls follow, before its retry time
- **THEN** the job does not run and the round succeeds

#### Scenario: A webhook after the limit
- **WHEN** a job has failed its limit of rounds, and a webhook trigger with no new input follows, before its retry time
- **THEN** the job does not run and the round succeeds

#### Scenario: The cause of the suspension
- **WHEN** a job with a limit of three rounds fails three rounds in a row, with the errors `GitHubOperationError`, `RoadmapRefineError` and `GitHubOperationError`
- **THEN** the log line that suspends the job names the cause `ci_infra` three times

#### Scenario: The limit follows the setting
- **WHEN** `service.max_failed_rounds` is 4 and a job fails three rounds in a row on the same input
- **THEN** the job is not suspended, and a fourth failed round suspends it

#### Scenario: A plain error
- **WHEN** a job fails with a `ValueError`
- **THEN** the cause of that round is `ci_infra`

### Requirement: The ledger keeps the causes of a job
The ledger record SHALL hold the causes, so a restart keeps them. A record in the format without causes SHALL load, and its causes SHALL read as `unknown`.

#### Scenario: A file written by the running version
- **WHEN** the ledger file holds records in the format that the running version writes, and a new process starts over it
- **THEN** the start succeeds and the ledger holds those records, with their causes

#### Scenario: A restart keeps the causes
- **WHEN** a ledger with the recorded causes `provider` and `plan_defect` is written, and a new process loads the record
- **THEN** the new ledger holds those two causes in that order

#### Scenario: A record from before the causes
- **WHEN** the ledger file holds an entry of a job at the limit, with no causes, and a new process starts over it
- **THEN** the start succeeds, the job is suspended, and its causes read as `unknown`

### Requirement: A round that the stop of the Service ends is not a failed round
A round that ends with the error that the request budget raises when the Service is stopping, or with an error that has it as its cause, SHALL leave the count of failed rounds of its job as it was. A group of errors SHALL be a stop only when each member is. The stage job SHALL end with that error and SHALL make no failed item of it. Such a round SHALL count as `result="stopped"` and log no error line.

#### Scenario: Rounds that a stop ends
- **WHEN** three rounds of a job end with the stop error of the budget, and a normal round follows
- **THEN** the count of the job did not change, the job is not suspended, and the normal round runs the job

#### Scenario: A stop in the cause chain
- **WHEN** a round of a job ends with an error whose cause is the stop error of the budget
- **THEN** the round does not count as a failed round

#### Scenario: A stop does not clear a count
- **WHEN** a job has failed one round for a real reason, a stop ends the next round, and a real failure follows, with the same input each time
- **THEN** the count of the job is 2 after the last round

#### Scenario: A stop in the stage job
- **WHEN** a write of the stage job meets the stop error of the budget
- **THEN** the stage job ends with that error, and it makes no failed item of it

### Requirement: A stop of the Service does not hide a failed item
When an item failed for a real reason before the stop, in the plan or in an earlier write, the stage job SHALL record the failure in the job record of the item and then end with the stop. The refine job SHALL end with the failure of those items, so the round counts.

#### Scenario: A stop after a failed item
- **WHEN** an item of the stage job failed for a real reason, in the plan or in an earlier write, and a later write meets the stop error of the budget
- **THEN** the job record of that item holds the failure, and the stage job ends with the stop

#### Scenario: A stop in the refine job after a failed item
- **WHEN** the model call failed for an item of the refine job, and a write meets the stop error of the budget
- **THEN** the refine job ends with the failure of that item, and the round counts as a failed round

### Requirement: A suspended installation and a header-less 403 to a write are refusals
The Service SHALL read as a refused identity a reply that says the App installation is suspended, and a 403 to a write whose answer is no rate limit and has no `x-ratelimit-*` header.

#### Scenario: A suspended installation
- **WHEN** a job's write through gh fails with `gh: This installation has been suspended (HTTP 403)`
- **THEN** the Service halts, and one error log line names the identity

#### Scenario: A write refused with no rate-limit header
- **WHEN** a job's write through the GitHub session gets a 403 whose answer has no `x-ratelimit-*` header, no `retry-after` header and a message that names no rate limit
- **THEN** the Service halts, and one error log line names the identity

#### Scenario: A token mint of a suspended installation
- **WHEN** the token mint gets a 403 with the message `This installation has been suspended` and no rate-limit header
- **THEN** the fetch raises `GitHubUnauthenticatedError`, and the Service halts

### Requirement: A restart keeps what stops the Service
The Service SHALL keep its halt, the GitHub requests of its budget window and its ledger of failed rounds in files in the `roadmap` directory of its data directory, and a Service that starts SHALL read them back. It SHALL write each request to the budget file when it sends the request. A Service that starts halted SHALL start no round. A file that cannot be read SHALL stop the start with an error that names it.

#### Scenario: A pod stops in the middle of a round
- **WHEN** the Service sends 3 requests of a round and the pod stops before the round ends
- **THEN** the budget file holds 3 requests, and the Service that starts next has spent 3 requests

#### Scenario: A restart over the same volume
- **WHEN** a Service halts after 60 requests in the window, a job fails its limit of rounds, and a new Service starts over the same directory with its request count and its metrics at zero
- **THEN** the new Service is halted, its budget has spent 60 requests, and the job does not run at the next poll

#### Scenario: A record that cannot be read
- **WHEN** the budget record or the ledger record holds text that is not a record
- **THEN** the start fails with an error whose details name the file

### Requirement: A rate limit holds every worker
When a GitHub request of one worker meets a rate limit, no worker SHALL send a GitHub request of the identity before the wait that the rate limit asks for ends, also when the request is not sent again because its retries are spent.

#### Scenario: A secondary limit with retry-after
- **WHEN** one worker's request gets a 403 with `retry-after: 60` and another worker then sends a request
- **THEN** the first worker waits 60 s before its retry, and the other worker's request waits until those 60 s end

#### Scenario: The last rate limit of a request
- **WHEN** one worker's request meets a secondary limit at each attempt, through the session with `retry-after: 60` or through gh, its round fails when its retries are spent, and another worker then sends a request
- **THEN** the other worker's request waits at least 60 s after the last refusal

### Requirement: The Service shows its budget and each hold
The Service's `/metrics` SHALL hold `devops_cli_service_budget_limit_requests`, the hourly budget, and `devops_cli_service_budget_spent_requests`, the GitHub requests of the resource `core` in the last hour as of the last request or check. The Service SHALL add 1 to `devops_cli_service_budget_holds_total` each time a hold of a window begins.

#### Scenario: A hold that begins, ends and begins again
- **WHEN** a budget of 100 sees 100 requests and two checks, then the window slides past those requests, then 100 more requests and a check
- **THEN** the gauges and the counter read (limit 100, spent 0, holds 0), then (100, 100, 1), then (100, 0, 1), then (100, 100, 2)

#### Scenario: Another resource passes during a hold
- **WHEN** a request of the resource `core` waits for its full window, and a GraphQL request passes between two of its checks
- **THEN** the counter of the holds reads 1

### Requirement: The Service shows each suspended job
`devops_cli_service_job_suspended` SHALL be 1, with the labels `repo`, `row` and `class`, while a job has failed its limit of rounds in a row, and 0 after it fails on new input or succeeds. The label `class` SHALL be the class of the last cause of the job, or `unknown` when that cause is no failure class. When the class of a job changes, or its entry clears, the series of the old class SHALL read 0. A ledger and a budget read back at start SHALL show what they hold.

#### Scenario: A job that fails its limit of rounds
- **WHEN** a ledger with a limit of 2 counts failures of one job on input a, a, b and b, then a success
- **THEN** the job's gauge reads 0, 1, 0, 1, then 0

#### Scenario: A class that changes
- **WHEN** a job fails twice with the class `provider` and a third time with the class `parser` on one input
- **THEN** the series with `class="parser"` reads 1 and the series with `class="provider"` reads 0

#### Scenario: A restart over the same volume
- **WHEN** a new Service starts over a volume whose records hold 60 requests of the window and a suspended job
- **THEN** its budget gauge reads 60 and the job's gauge reads 1

#### Scenario: A record from before the classes
- **WHEN** the ledger file holds an entry at the limit whose cause is the name `GitHubOperationError`
- **THEN** the gauge of the job reads 1 with `class="unknown"`

### Requirement: The Service limits its model calls to a configured count in flight
The Service SHALL keep one pool of model call slots for each model tier: the local tier, whose model names `is_local_tier` accepts, with the slots of `service.model_call_concurrency`, default 1, and the hosted tier, every other model, with the slots of `service.model_call_concurrency_hosted`, default 4. A lane that cannot take a slot SHALL wait in the Service's process, where no stall timer runs. The Service SHALL set the limits from its settings at start.

#### Scenario: Two lanes send a model call at the same time
- **WHEN** the Service has a limit of 1 for the tier of the calls, two lanes each send a slow model call at the same time, and each call holds its slot while it sends
- **THEN** at most one call is in flight at once, and both calls finish

#### Scenario: A lane waits for a held slot
- **WHEN** the Service has a limit of 1 for the local tier, one call holds the local slot, and a lane sends a local-tier model call
- **THEN** the lane waits in the process and sends its call once the other call releases the slot

#### Scenario: The limit is raised
- **WHEN** the Service has a limit of 2 for the local tier, four lanes each send a slow local-tier model call at the same time, and each call holds its slot while it sends
- **THEN** at most two calls are in flight at once, and all four calls finish

#### Scenario: A local call does not wait behind a hosted call
- **WHEN** the Service has a limit of 1 for each tier, a hosted-tier call holds the hosted slot, a call with a model name that starts with `local/` starts, and a second such call starts while the first holds the local slot
- **THEN** the first local call takes its slot with no wait, and the second local call waits until the first ends

### Requirement: The hourly budget has a variable and a description
`DEVOPS_CLI_SERVICE_GITHUB_REQUESTS_PER_HOUR` SHALL set `service.github_requests_per_hour`, and `devops config show` and `devops config env` SHALL list the setting and the variable, each with a description.

#### Scenario: The variable sets the budget
- **WHEN** `DEVOPS_CLI_SERVICE_GITHUB_REQUESTS_PER_HOUR` is `2000` and the settings load
- **THEN** `service.github_requests_per_hour` is 2000

#### Scenario: A budget of zero
- **WHEN** `DEVOPS_CLI_SERVICE_GITHUB_REQUESTS_PER_HOUR` is `0` and the settings load
- **THEN** the load stops with an error that names the variable

#### Scenario: The setting is listed
- **WHEN** `devops config show --json` runs
- **THEN** a row has the key `service.github_requests_per_hour`

### Requirement: A comment of a person starts a suspended job again
The input of a job that failed a round SHALL hold the creation time of the newest comment of a person on an issue. The comment SHALL NOT be older than the last success of the job. A new comment of a person SHALL make the input differ from the input of the failed rounds. So a suspended job runs again and counts its failed rounds from one. A comment made before the last success, and a poll with no new comment, SHALL leave the input as it was.

#### Scenario: A person comments on a suspended job
- **WHEN** a job has failed its limit of rounds, a person with the association OWNER comments on an issue, and a poll follows
- **THEN** the job runs again in that round

#### Scenario: A restarted job counts from one
- **WHEN** a job runs again after a comment of a person and keeps failing with no further comment
- **THEN** the job runs for its limit of rounds and then does not run

#### Scenario: A poll with no new comment
- **WHEN** a job failed its limit of rounds with a person's comment in its input, and two polls follow with no new one
- **THEN** the job does not run at either poll

#### Scenario: A comment made before the last success
- **WHEN** a person comments, the job then succeeds once, and the job then fails its limit of rounds
- **THEN** the job does not run at the next poll

#### Scenario: A comment that a page of newer comments follows
- **WHEN** a job failed its limit of rounds with a person's comment in its input, and a bot then makes 100 comments
- **THEN** the job runs at the next poll, and counts its failed rounds from one

### Requirement: Only a person with write access is a person
A person SHALL be an author whose association is OWNER, MEMBER or COLLABORATOR. The login of a person SHALL NOT end in `[bot]`. A person SHALL NOT be the account that the process acts as. A comment of any other author, and a comment on a pull request, SHALL leave the input of a suspended job as it was.

#### Scenario: The App bot comments
- **WHEN** a job has failed its limit of rounds and `devops-cli-service[bot]` with the association CONTRIBUTOR comments on an issue of its repository
- **THEN** the job does not run at the next poll

#### Scenario: A bot with write access comments
- **WHEN** a job has failed its limit of rounds and `dependabot[bot]` with the association COLLABORATOR comments
- **THEN** the job does not run at the next poll

#### Scenario: The account of the process comments
- **WHEN** a job has failed its limit of rounds and the account that the process acts as comments with the association OWNER
- **THEN** the job does not run at the next poll

#### Scenario: An account with no write access comments
- **WHEN** a job has failed its limit of rounds and an account with the association NONE comments
- **THEN** the job does not run at the next poll

#### Scenario: A person comments on a pull request
- **WHEN** a job has failed its limit of rounds and a person with the association OWNER comments on a pull request
- **THEN** the job does not run at the next poll

### Requirement: A round reads at most one page of comments
A round SHALL read one listing of the comments of its repository for all the jobs of the lane that need it. The listing is newest first. It starts at the oldest last success among those jobs, or at the first comment when one of them never succeeded. The round SHALL stop at the first comment of a person or after the newest 100 comments, whichever comes first.

#### Scenario: Three failed jobs in one lane
- **WHEN** three jobs of a lane have each failed a round, and a poll follows
- **THEN** the round asks the store for the comments once, and takes no more comment than the first of a person

#### Scenario: Only comments of a bot
- **WHEN** a job has failed its limit of rounds, a bot made 250 comments after its last success, and a poll follows
- **THEN** the round takes 100 comments, and the job does not run

#### Scenario: A failed read
- **WHEN** a job has failed a round, and the read of the comments fails in the next round
- **THEN** the round ends with the error of the read, and the job does not run. Its count of failed rounds stays as it was

### Requirement: A round reads comments only for a job that failed
A round SHALL read the comments only when a job that may run in it holds a failed round. A round that a webhook started SHALL read them as a poll does, so the input of a job is the same in both. A round with no failed job and a dry run SHALL read no comment. A read that fails SHALL count as no failed round of a job.

#### Scenario: No failed job
- **WHEN** no job of the lane has failed a round, and a poll follows
- **THEN** the round does not read the comments

#### Scenario: A round that a webhook started
- **WHEN** a job has failed its limit of rounds, a person comments, and webhook rounds and polls follow in turn while the job still fails
- **THEN** the job runs for its limit of rounds and then does not run

#### Scenario: A dry run
- **WHEN** a job has failed its limit of rounds and a round runs with `dry_run`
- **THEN** the round does not read the comments

### Requirement: The store lists the comments of the repository newest first
`GitHubRoadmapStore.comments_since` SHALL read `repos/<repo>/issues/comments` with `sort=created`, `direction=desc` and 100 comments a page. It SHALL add the `since` time in UTC when one is given. It SHALL ask for a page only when the caller needs a comment of it. So a caller that stops at the first comment that it wants sends no request for another page.

#### Scenario: The listing path
- **WHEN** a caller reads the comments since 2026-11-05 12:00 UTC
- **THEN** the store sends one request for `issues/comments?sort=created&direction=desc&since=2026-11-05T12:00:00Z&per_page=100`, and each comment holds its author login, association and creation time

#### Scenario: No time
- **WHEN** a caller reads the comments with no `since` time
- **THEN** the request has no `since` parameter

#### Scenario: A caller that stops at the first comment
- **WHEN** the first page links a next page and the caller takes only the first comment
- **THEN** the store sent one request

#### Scenario: A caller that takes one page
- **WHEN** the first page holds 100 comments and links a next page, and the caller takes 100 comments
- **THEN** the store sent one request

#### Scenario: A comment on a pull request
- **WHEN** the listing holds a comment with the `html_url` path `/pull/844` and one with `/issues/844`, and both have the `issue_url` `issues/844`
- **THEN** the first comment says that it is on a pull request, and the second does not

### Requirement: The suspension line names the new inputs
The log line that suspends a job SHALL name the failure class of the rounds and the time of the next probe round, and SHALL say that a change of an issue that the job reads or a comment of a person runs the job at once.

#### Scenario: The line names the comment
- **WHEN** a job fails its limit of rounds with the class `provider`
- **THEN** the log line that suspends the job contains `provider`, the time one hour after the last failed round, and `a comment of a person`

### Requirement: The budget counts the requests that GitHub counts
The hourly budget SHALL leave out a request that GitHub answers with status 304, because GitHub does not count such an answer against its primary rate limit. The request SHALL leave the window, the budget file and the cost of a round when its answer comes. A request with no answer SHALL stay in the budget. `devops_cli_service_budget_spent_requests` SHALL show the requests that the budget counts. `devops_cli_github_requests_total` SHALL still count every request with its `status`.

#### Scenario: A conditional request that gets a 304 answer
- **WHEN** the Service reads a URL twice through the GitHub session, and GitHub answers the second read with 304
- **THEN** the budget has spent 1 request, and `devops_cli_github_requests_total` holds one request with status 200 and one with status 304

#### Scenario: A request that gets no answer
- **WHEN** the connection of a request is refused
- **THEN** the request stays in the budget

#### Scenario: A refund reaches the file and the cadence
- **WHEN** a budget of 360 admits 40 requests, 20 of them get a 304 answer, and one round ends
- **THEN** the window and the budget file hold 20 requests, and the poll interval is the one that a cost of 20 requests gives

### Requirement: The Service shows each state record that it could not write
`devops_cli_service_state_unkept` SHALL be 1, with the label `record` set to `budget`, `halt` or `ledger`, after the last write of that record failed, and 0 after the next write of that record that works. A failed write SHALL stay one error log line, and the Service MUST NOT raise from the write. The Service SHALL set the gauge to 0 for each `StateRecord` when it starts, so each series exists before the first write of its record.

#### Scenario: A budget write error
- **WHEN** the budget record cannot be written and a request is admitted, then the record can be written and the next request is admitted
- **THEN** `admit` raises nothing, one error log line names the record, the series `budget` reads 1, then 0, and the series of the other records do not exist

#### Scenario: A halt write error
- **WHEN** GitHub refuses the identity and the halt record cannot be written
- **THEN** the Service is halted in memory, and the series `halt` reads 1

#### Scenario: A ledger write error
- **WHEN** a job fails a round and the ledger record cannot be written, then the record can be written and the job succeeds
- **THEN** the round is counted in memory, the series `ledger` reads 1, then 0

#### Scenario: A record that cannot be read
- **WHEN** the ledger record holds text that is not a record at Service start
- **THEN** the start fails with an error that names the file, and the series `ledger` reads 0, not 1

#### Scenario: A Service that starts with no write
- **WHEN** an offline test starts the Service and writes no state record
- **THEN** the series of `devops_cli_service_state_unkept` of each `StateRecord` reads 0

### Requirement: A suspended job runs a probe round after its wait
At or past its limit of failed rounds on one input, a job's ledger entry SHALL get `retry_after`: the time of the round plus `RETRY_AFTER` of the class of the last failure. A job past that time SHALL run one probe round with no new input. A failed probe round SHALL add 1 to the count and set a new `retry_after`. A successful one SHALL clear the entry. A round below the limit SHALL set no `retry_after`.

#### Scenario: The wait of a provider failure
- **WHEN** a job fails its limit of rounds with the class `provider` at 13:30, and polls follow with no new input
- **THEN** the job does not run in the polls before 14:30 and runs in the first poll from 14:30

#### Scenario: The wait of a parser failure
- **WHEN** a job fails its limit of rounds with the class `parser` at 13:30
- **THEN** the job runs in the first poll from 19:30

#### Scenario: A class with no wait
- **WHEN** a job fails its limit of rounds with the class `head_moved`
- **THEN** the job runs in the next round

#### Scenario: A probe round that fails
- **WHEN** the probe round of a job fails on the same input
- **THEN** the count is the limit plus 1 and `retry_after` is the time of that round plus the wait of the class, and the job does not run before it

#### Scenario: A probe round that succeeds
- **WHEN** the probe round of a job succeeds
- **THEN** the ledger holds no entry for the job, and the next failures count from 1

### Requirement: A new input and an old record keep the digest rule
A new input SHALL run a suspended job at once, before its `retry_after`, and a failure on a new input SHALL restart the count at 1 with no `retry_after`. A poll or a webhook alone SHALL bring no new input to any row. A ledger entry of four or five fields, written before `retry_after`, SHALL load with no `retry_after` and keep the digest rule: the job stays suspended on the same input at any later time. A ledger file that cannot be read SHALL still stop the start with an error that names it.

#### Scenario: A new input before the time
- **WHEN** a person comments before `retry_after`, and the job fails in the round that follows
- **THEN** the job ran in that round, its count is 1, and its entry has no `retry_after`

#### Scenario: A webhook round before the time
- **WHEN** a round of a `labeled` delivery comes before `retry_after`
- **THEN** the job does not run, and its entry does not change

#### Scenario: A lane that reads no change
- **WHEN** a row of `NO_MODEL_ROWS` or `MODEL_ROWS` is suspended, and polls come each 10 minutes
- **THEN** the row runs no round before its `retry_after`, runs one probe round at that time, and not each hour

#### Scenario: A record of five fields
- **WHEN** the ledger file holds an entry of 5 fields at the limit, and a poll comes 30 days later on the same input
- **THEN** the file loads, the job is suspended, and it runs on a new input

#### Scenario: A record that cannot be read
- **WHEN** the ledger file holds text that is not a record, or an entry whose `retry_after` is no time
- **THEN** the start fails with an error that names the file

### Requirement: The Service shows the seconds before the next probe round
`devops_cli_service_job_retry_after_seconds` SHALL hold, with the labels `repo`, `row` and `class`, the seconds from the last failed round or check of a suspended job to its `retry_after`, and 0 for a job with no `retry_after`, for a job that is past it and for a job that succeeded.

#### Scenario: The seconds fall with the checks
- **WHEN** a job with the class `provider` reaches its limit, and a round checks it 10 minutes later and one hour later
- **THEN** the gauge reads 3600 after the failure, 3000 after the first check and 0 after the second

#### Scenario: A job that succeeds
- **WHEN** a suspended job succeeds in a probe round
- **THEN** the gauge of its last class reads 0

### Requirement: No new work starts once the Service stops
When the Service stops, no worker SHALL start a round, no round SHALL start a row, and the stage and refine rows SHALL start no next item. A row that the stop keeps from its start SHALL count no job and no failed round, and SHALL stay due.

#### Scenario: A round in flight at the stop
- **WHEN** the Service stops while a round runs and a trigger is pending
- **THEN** the round runs to its end, reads that the Service stops, and no round starts for the pending trigger

#### Scenario: A row after the stop
- **WHEN** the Service stops during the first row of a round
- **THEN** the next due row does not start, the round ends with the stop error, that row counts no job, and the next round runs it

#### Scenario: A stage item after the stop
- **WHEN** the Service stops while the stage job plans the first of three items
- **THEN** the first item gets its draft pull request, no other item is planned, and no item holds a failure

#### Scenario: A refine item after the stop
- **WHEN** the Service stops while the refine job refines the first of three items
- **THEN** the first item is written, the round ends with the stop error, and the next round takes the other two items

### Requirement: A stop of the Service drains in two bounded phases
The rounds in flight SHALL get `CONST_SERVICE_STOP_DRAIN_SECONDS` to end. Then the request budget SHALL refuse every GitHub request with the stop error, also one the window has room for, and the rounds still in flight SHALL get `CONST_SERVICE_STOP_CUT_SECONDS` to end. The grace period of the Service pod SHALL be `CONST_SERVICE_STOP_GRACE_SECONDS`, more than the sum of the two waits and `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS`.

#### Scenario: A cut budget
- **WHEN** the budget is cut and its window has room
- **THEN** a request fails with the stop error

#### Scenario: A round past the drain wait
- **WHEN** a round still runs at the end of the drain wait and sends a GitHub request
- **THEN** the request fails with the stop error, the round counts as `stopped`, and the Service logs that the drain wait is over

#### Scenario: The grace period covers the waits
- **WHEN** a test reads `CONST_SERVICE_STOP_GRACE_SECONDS`
- **THEN** it is more than `CONST_SERVICE_STOP_DRAIN_SECONDS`, `CONST_SERVICE_STOP_CUT_SECONDS` and `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` together

#### Scenario: The grace period of the pod
- **WHEN** a person runs `kubectl -n devops get deployment roadmap-service -o jsonpath='{.spec.template.spec.terminationGracePeriodSeconds}'`
- **THEN** it prints the value of `CONST_SERVICE_STOP_GRACE_SECONDS`

### Requirement: A repository with no open work polls at the idle interval
The configuration SHALL define `service.poll_interval_idle_seconds` in the `service` section with a default of 600 seconds, and SHALL refuse a value below `service.poll_interval_seconds` with an error that names both settings. The Service SHALL give a repository with no open issue and no open pull request the idle interval, and one with open work the normal interval. A webhook delivery SHALL clear the idle state and start the update at once.

#### Scenario: The default idle interval
- **WHEN** the configuration loads with no value for `service.poll_interval_idle_seconds`
- **THEN** the loaded value is 600 seconds

#### Scenario: An idle interval below the normal one
- **WHEN** the configuration sets `poll_interval_seconds` to 120 and `poll_interval_idle_seconds` to 60
- **THEN** loading the configuration fails with an error that names both settings

#### Scenario: A repository with no open work
- **WHEN** the repository has zero open issues and zero open pull requests, and the idle interval is 600 seconds
- **THEN** the next poll for the repository is due after 600 seconds

#### Scenario: A repository with open work
- **WHEN** the repository has one open issue or one open pull request, and the normal interval is 300 seconds
- **THEN** the next poll for the repository is due after 300 seconds

#### Scenario: A webhook on an idle repository
- **WHEN** a webhook delivery arrives for a repository in the idle state
- **THEN** the idle state ends and the update starts at once

### Requirement: One lane reads the open work of a repository
After a round, only the lane that holds the row `intake` SHALL read whether the repository has open work, and that read SHALL set the idle state of the repository. No other lane SHALL send the read.

#### Scenario: One poll of every lane
- **WHEN** every lane that `service_jobs` builds runs a round for one poll of a repository with open Items
- **THEN** the open issues of the repository are read once, under the row `idle_check`, and the repository is not idle

### Requirement: A 403 whose message names a rate limit is a rate limit
The GitHub session SHALL read a 403 whose message holds a rate-limit phrase of the gh-output table as a rate limit, also with no rate-limit header. It SHALL send the request again at most `DEFAULT_GH_MAX_RETRIES` times and then raise `GitHubRateLimitError`. The Service SHALL NOT read the answer as a refused identity.

#### Scenario: A redelivery write that GitHub rate-limits
- **WHEN** each `POST /app/hook/deliveries/<id>/attempts` gets a 403 with the message `API rate limit exceeded for integration ID 1.` and no rate-limit header
- **THEN** the session sends the first POST three times with a wait of at least `DEFAULT_GH_SECONDARY_RATE_WAIT`, 60 s, before each resend, the `redeliver` row raises `GitHubRateLimitError`, and it sends no POST for the next delivery

#### Scenario: A comment write that GitHub rate-limits
- **WHEN** a job's write through the GitHub session gets that answer
- **THEN** the Service does not halt, and it counts no refused identity

#### Scenario: A token mint that GitHub rate-limits by its message
- **WHEN** the token mint gets that answer
- **THEN** the fetch raises `GitHubRateLimitError`, and the Service halts no lane

#### Scenario: A read that GitHub rate-limits by its message
- **WHEN** each attempt of a GET gets a 403 with the message `API rate limit exceeded for user ID 1.` and no rate-limit header
- **THEN** the session raises `GitHubRateLimitError`

### Requirement: A wait for a model call slot has a timeout
A lane SHALL wait for a model call slot of the Service at most `service.model_call_slot_timeout_seconds`, default 1800. A call that has no slot when the timeout passes SHALL fail with an `AIClientError` that names the tier and its count of slots.

#### Scenario: The Service installs the hosted limit and the timeout
- **WHEN** the Service starts with `service.model_call_concurrency_hosted` 1 and `service.model_call_slot_timeout_seconds` 0.01, one hosted-tier call holds the hosted slot, a local-tier call starts, and a second hosted-tier call starts
- **THEN** the local-tier call takes its slot, and the second hosted-tier call fails with an `AIClientError` that names the slots of the hosted tier

### Requirement: A structured call takes its slot before its model run
`chat_structured` SHALL take the model call slot of its tier before the pydantic-ai run starts and SHALL hold it until the run ends, so the `invoke_agent` and `chat` spans of the run do not include the wait for the slot.

#### Scenario: The chat span starts after the slot is free
- **WHEN** a test sets the local limit to 1, holds the local slot in one thread, starts `chat_structured` with a pydantic-ai test model and a `local/` model name in a second thread, and frees the slot while the call waits
- **THEN** the `chat` span of the call starts after the slot is free, and the `ai.llm.model_call_slot` span of the call is a child of its `ai.client.chat_structured` span and ends before the `chat` span starts
