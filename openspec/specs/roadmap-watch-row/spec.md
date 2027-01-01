# roadmap-watch-row Specification

## Purpose
Observe all open plan and delivery pull requests for a repository with batched GraphQL queries, back off repeated polling on failed heads, and route lifecycle actions through pure state evaluation.

## Requirements

### Requirement: NO_MODEL_ROWS holds the watch row
`NO_MODEL_ROWS` SHALL hold a row named `watch` that replaces `pr_conflicts`. The row SHALL need no clone, SHALL call no model, and SHALL be due on a first run and every `DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES` minutes.

#### Scenario: The due table holds watch
- **WHEN** `DEFAULT_DUE_TABLE` (`NO_MODEL_ROWS`) is read
- **THEN** it holds `watch` and not `pr_conflicts`, and `watch` needs no clone and is due on a first run

### Requirement: Watch reads open roadmap pull requests with one GraphQL query
A round of the `watch` row with no delivered pull request number SHALL query all open roadmap pull requests of a repository using one GraphQL query including `headRefOid`, `isDraft`, `mergeable`, and `statusCheckRollup`. When a GraphQL quota hold is active, it SHALL fall back to REST requests with conditional ETags.

#### Scenario: Open pull requests read via GraphQL
- **WHEN** the watch row executes a round with no delivered pull request number for a repository with open pull requests
- **THEN** it issues one GraphQL request to retrieve open pull request details and check runs

### Requirement: Watch maintains a ledger with failed head backoff
The watch row SHALL keep a ledger recording the pull request number, head SHA, verdict, and next read time. It SHALL NOT re-read checks for a failed head within 30 minutes unless the head commit or base branch moves. A due pull request that got no Job because an exception ended the fix-checks round, or because GitHub did not give its head, SHALL have no new next read time. One that the round holds on purpose SHALL keep it.

#### Scenario: Failed head is not re-read within 30 minutes
- **WHEN** a pull request head has failed checks and 10 minutes have elapsed
- **THEN** the row skips re-reading the checks and keeps the existing verdict

#### Scenario: Head change clears the backoff
- **WHEN** a new commit is pushed to a previously failed pull request
- **THEN** the row reads the new head immediately

#### Scenario: The cluster refuses the start of a fix Job
- **WHEN** a round has two pull requests with a due `fix_checks` step, and the Kubernetes API refuses the create of the first or of the second Job
- **THEN** the round goes on with an empty result of the fix-checks round, the ledger holds no `next_read_at` for each pull request with no Job, a pull request whose Job started keeps its `next_read_at`, and a round 5 minutes later starts each missing Job and no second Job

#### Scenario: A stop signal in the fix-checks round
- **WHEN** `AttemptKilled` is raised at the first start, between two starts, or after the API made the second Job
- **THEN** `AttemptKilled` propagates, the ledger holds no `next_read_at` for each pull request whose start did not end, and the next round leaves one Job for each pull request

#### Scenario: GitHub does not give the head before the start
- **WHEN** the read of the current head of a due pull request fails before the start of its fix Job
- **THEN** the round starts the Jobs of the other due pull requests, the ledger holds no `next_read_at` for that pull request, and a round 5 minutes later starts its Job

#### Scenario: The pull request is closed or its head moved
- **WHEN** the read before the start gives a closed pull request or another head
- **THEN** the round starts no Job and the entry keeps its `next_read_at`

### Requirement: The due_steps pure function routes pull request states
`due_steps(state)` SHALL return the due actions of a pull request and `()` when held by a live unit. Unclaimed ready bot PRs with failed required checks or conflicts SHALL return `draft` while `draft_cycles < 3` and `stop` at cycle 3 (`#5505`). For `CONFLICT`, stopped items, forks, and untrusted authors SHALL return `()`; other trusted same-repo PRs SHALL route to `fix_conflict` (or `stop` for unowned delivery drafts), with no conflict comment.

#### Scenario: Bot pull request is ready
- **WHEN** a bot pull request has all checks passing
- **THEN** `due_steps` returns the `ready` step

#### Scenario: Person pull request has a conflict
- **WHEN** a same-repo pull request from a trusted person has merge conflicts with the default branch
- **THEN** `due_steps` returns the `fix_conflict` step and posts no conflict comment

#### Scenario: Pull request is merged or closed
- **WHEN** a pull request is merged or closed
- **THEN** `due_steps` returns `status_sync` (and `cleanup` if it is a plan)

#### Scenario: A bot pull request with a failed test check
- **WHEN** a bot pull request has a failed `Tests & Coverage (shard 2)` check and a failed `Tests & Coverage` check
- **THEN** `due_steps` returns `fix_checks`, and the check of the unit is the shard

#### Scenario: A claimed bot pull request with a failed test check
- **WHEN** a bot pull request, a draft or a ready one, has a failed `Tests & Coverage` check, and an owner label of an agent or a person claims its item or the pull request
- **THEN** `due_steps` returns `()`, and the watch row creates no fix-checks Job

#### Scenario: The claim of the Service leaves the fix unit due
- **WHEN** a bot pull request has a failed `Tests & Coverage` check, and `owner/service` is the only owner label on its item and on the pull request
- **THEN** `due_steps` returns `fix_checks`

#### Scenario: A failed title check gets no fix unit
- **WHEN** a delivery draft has a failed `Semantic PR title` check
- **THEN** `due_steps` returns `stop` and no `fix_checks`

#### Scenario: A cancelled check of a delivery draft
- **WHEN** the `Tests & Coverage` check of a delivery draft is cancelled
- **THEN** `due_steps` returns `stop`

#### Scenario: A delivery draft whose unit ended
- **WHEN** a delivery draft in mode `on` has a failed `Tests & Coverage` check whose unit ended with no repair
- **THEN** `due_steps` returns `stop` and no `fix_checks`

#### Scenario: Bot pull request routing for CONFLICT
- **WHEN** `due_steps` evaluates an unclaimed bot pull request draft with `PRVerdict.CONFLICT`
- **THEN** it returns `(DueStep.FIX_CONFLICT,)`

#### Scenario: Ready bot pull request with failed required check drafts
- **WHEN** `watch` reads a ready bot pull request whose required check failed and `watch.cycles` is below 3
- **THEN** `due_steps` returns `draft`, `mark_draft` runs, and `watch.cycles` increments by 1

#### Scenario: Ready bot pull request stops on fourth cycle
- **WHEN** `watch.cycles` is 3 for the pull request and a required check fails or a conflict persists
- **THEN** 0 draft requests are sent and a `Blocked` stop with `FailureAction.WAIT` is written

### Requirement: Dry run sends zero requests
In dry-run mode, the watch row SHALL send zero network requests.

#### Scenario: Dry-run execution
- **WHEN** `run_due_jobs` runs with `dry_run=True`
- **THEN** the watch row sends zero requests to GitHub

### Requirement: An error of the fix-checks round does not stop the watch row
When the fix-checks round raises a Kubernetes error, such as `ClusterJobError`, or a `ConfigurationError`, the watch row SHALL log it, count it in `devops_cli_service_fix_checks_jobs_total` with the result `round_error`, keep its ledger, and give its result with an empty fix-checks round.

#### Scenario: A missing CronJob
- **WHEN** a bot pull request is due for a fix and CronJob `devops-cli-runner` is missing
- **THEN** the row logs and counts `round_error`, writes its ledger, and gives its result

#### Scenario: Limits that do not nest
- **WHEN** a bot pull request is due for a fix and `roadmap.implement.step_time_limit_seconds` gives a deadline above the cap
- **THEN** the row logs and counts `round_error`, writes its ledger, and gives its result

### Requirement: The watch row marks a plan draft ready only when draft readiness allows it
For a green bot draft that an item records as `stage.pr`, the watch row SHALL read the draft with `read_ready_draft` and SHALL mark it ready only when `draft_readiness` answers ready. The kind of the draft SHALL come from the record, so a pull request that the item records as `stage.pr` and as `implement.pr` is judged as its delivery. The row SHALL keep a refused head in the ledger field `ready_head` and SHALL judge that head once.

#### Scenario: A delivery on the plan branch with an unticked task group
- **WHEN** an item records one green draft as `stage.pr` and as `implement.pr`, and task group 5 of its change has a task that is not ticked
- **THEN** two rounds of the row send no `gh pr ready` and record no `stage.ready`

#### Scenario: A green plan draft that the decision allows
- **WHEN** an item records a green bot draft as `stage.pr` and `draft_readiness` answers ready
- **THEN** the row marks it ready and records `stage.ready`

### Requirement: The watch row marks a delivery draft ready after a fix or a drafted end
For a delivery draft with the verdict READY whose item holds no stop and records `fix_checks.result` as `repaired` or `rebased`, or `implement.result` as `drafted`, the watch row SHALL run only the ready path of the step `fix-checks`, once for each head that it reported on, with `--confirm` only in mode `on` of `roadmap.fix_checks.mode`. A Staged item that delivers on its plan pull request SHALL get the same guards on the plan path. The row SHALL send no request for each other delivery draft.

#### Scenario: A repaired draft gets the ready path once
- **WHEN** a delivery draft that a fix Job repaired has passing checks, and the row runs twice on its head in mode `plan`
- **THEN** the row runs the ready path once, with no `--confirm` and with `ready_only`

#### Scenario: A drafted end gets the ready path once
- **WHEN** a delivery draft whose implement Job recorded `implement.result` equal to `drafted` has passing checks, and the row runs twice on its head in mode `plan`
- **THEN** the row runs the ready path once, with no `--confirm` and with `ready_only`

#### Scenario: A draft of a stopped Job is left alone
- **WHEN** a delivery draft whose implement Job recorded `implement.result` equal to `stopped` has passing checks and no `fix_checks.result`
- **THEN** the row runs no ready path and sends GitHub only its GraphQL read

#### Scenario: A ready path that raises
- **WHEN** the ready path raises a GitHub error in the first round, and the row runs again on the same head
- **THEN** the row runs the ready path again

#### Scenario: A Staged delivery outside mode on
- **WHEN** a green drafted delivery draft is also the plan pull request of its item, in mode `plan` or `off`, or with an owner label
- **THEN** the row reads no draft and marks nothing ready

### Requirement: The pull request of a stopped item gets no fix unit
The watch row SHALL give no `fix_checks` to the pull request that the record of an item names as `implement.pr` while the item holds `implement.stopped`. A person owns the item until `implement: retry` clears the stop, and the ready path leaves the draft too.

#### Scenario: A new head after a stop
- **WHEN** the row stopped the item, and a new head of its draft has a failed `Tests & Coverage` check in mode `on`
- **THEN** the row hands no unit to the fix round, and the item stays Blocked

### Requirement: The watch row stops the item of a delivery draft that no actor takes
A delivery draft is a draft of `implement.pr` that the ready path takes with no owner label. A failed check has a repair owner only in mode `on` for a class in FIX_CHECK_CLASSES until its unit ends with no repair. For each other failed check, a cancelled or failed infrastructure check that spent its one try, the latest run of each name and a conflict, the `stop` due step SHALL stop the item once: one stop comment, Status Blocked, `implement.stopped`, the class and `implement.result` stopped.

#### Scenario: A failed check that no unit repairs
- **WHEN** the `Semantic PR title` check of a drafted delivery draft fails on a head that is not the head of the `implement.cancel_try` mark of the item, and the row runs three rounds
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names `Semantic PR title` and the one new try

#### Scenario: A cancelled check
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft is cancelled on a head that is not the head of the `implement.cancel_try` mark of the item
- **THEN** the item is Blocked with the class `ci_infra`, and it holds one stop comment that names the check and the one new try

#### Scenario: A conflict
- **WHEN** a drafted delivery draft has passing checks and a conflict with its base
- **THEN** the item is Blocked with the class `conflict`, and it holds one stop comment that names the conflict

#### Scenario: A unit that ended with no repair
- **WHEN** the fix-checks unit of the head and the failed `Tests & Coverage` check of a drafted delivery draft ended with the result `failed` and no failure class, in mode `on`
- **THEN** the item is Blocked with the class `test` and `implement.result` stopped

#### Scenario: A mode other than on
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft fails in mode `plan` or `off`
- **THEN** the item is Blocked with the class `test`

#### Scenario: A unit owns the check
- **WHEN** the `Tests & Coverage` check of a drafted delivery draft fails in mode `on`, and no unit of the head and the check ended
- **THEN** the row starts a fix Job with `--confirm`, and the item stays In Review

#### Scenario: A Staged item delivers on its plan pull request
- **WHEN** the drafted delivery draft is also the plan pull request of its item, and it has a cancelled or failed infrastructure check that spent the one try or a conflict
- **THEN** the item is Blocked, as for another delivery draft

#### Scenario: A claimed item
- **WHEN** the item or the pull request of a drafted delivery draft with a cancelled check holds an owner label
- **THEN** the row stops nothing

#### Scenario: A stop, then green checks
- **WHEN** the row stopped the item for a cancelled check, and the check passes on the same head
- **THEN** the row runs no ready path, and the item stays Blocked

#### Scenario: A cancelled run beside a newer passing run
- **WHEN** the rollup holds a cancelled run of a check and a newer passing run of the same check
- **THEN** the row stops nothing and runs the ready path

### Requirement: REST fallback tests backoff before reading check runs
In the REST fallback path (`_process_rest_pulls`), `watch` SHALL test whether the pull request head and base match an active failed-head backoff entry in the watch ledger before calling `read_check_runs`, skipping check-run requests and recording the pull request in `failed_heads` while counting it in `watched`.

#### Scenario: Failed head in backoff under GraphQL hold triggers zero check-run reads
- **WHEN** GraphQL quota is on hold, `watch_round` falls back to REST for an open pull request whose ledger entry holds verdict `FAILED`, the same head SHA and base branch, and `next_read_at` in the future
- **THEN** zero REST requests are sent to `/check-runs`, the result includes the pull request number in `failed_heads`, and `watched` counts it

### Requirement: The watch row takes a plan pull request by its number and its head branch
The watch row SHALL take a pull request as the plan of an item only when the record of the item names the number of the pull request as `stage.pr` and its head branch as `stage.branch`, and `stage.branch` names the item. For a pull request whose head branch is not the recorded branch, the row SHALL send no write for the item of the record.

#### Scenario: A draft on the recorded branch
- **WHEN** the record of an open item names a green draft of the bot and the branch `feat/1-plan-the-rows`, and the head branch of the draft is that branch
- **THEN** the row marks the draft ready and records `stage.ready`

#### Scenario: A draft whose head branch is not the recorded branch
- **WHEN** the record of an open item names a green draft and the branch `feat/1-plan-the-rows`, and the head branch of the draft is `feat/4107-add-the-rows`
- **THEN** the draft is not the plan of the item, and the round sends no write, over GraphQL and over REST

#### Scenario: Two items record one number
- **WHEN** two open items record the number of one draft, and the head branch of the draft is the recorded branch of the second item
- **THEN** only the second item gets `stage.ready`

### Requirement: Each round of the watch row reads the head branch before it takes a plan
The GraphQL query of the watch row SHALL read the head branch of each open pull request (`headRefName`). The REST round SHALL read the pull request before it takes the item of a record. The read of the plans that are no more open SHALL compare the head branch before it records `stage.ready` or sets a Status.

#### Scenario: The REST round reads a draft on the recorded branch
- **WHEN** the GraphQL quota is on hold, and the record of an open item names a green draft of the bot and its head branch
- **THEN** the row marks the draft ready

#### Scenario: A merged pull request on another branch
- **WHEN** the record of an open item names a pull request that merged and whose head branch is not the recorded branch
- **THEN** the round records no `stage.ready` for the item and sets no Status, over GraphQL and over REST

#### Scenario: A merged pull request on the recorded branch
- **WHEN** the record of an open item names a pull request that merged and whose head branch is the recorded branch
- **THEN** the round records `stage.ready` for the item

### Requirement: Refused green draft gets a reason comment
When the watch row refuses to mark a plan draft ready, it SHALL post one marked comment that holds the `draft_readiness` answer, its reason, and the next step.

#### Scenario: Refused green draft posts a marked reason comment
- **WHEN** a plan draft has passing checks and `draft_readiness` returns an answer other than `READY`
- **THEN** the row posts one comment with the marker `<!-- devops roadmap draft_readiness -->` holding the answer, reason, and a next-step line

### Requirement: Second round on the same head stays silent
The watch row MUST post no second reason comment for a head that it already judged.

#### Scenario: Second round on the same head posts no comment
- **WHEN** the row runs again on the same head and `entry.ready_head` already holds that head
- **THEN** the row posts no draft-readiness comment for that head

### Requirement: New refused head replaces the comment
The watch row SHALL replace the reason comment when a new head of the same draft is refused.

#### Scenario: New refused head replaces the comment
- **WHEN** a new head of the same draft gets a `draft_readiness` answer other than `READY`
- **THEN** the row updates the existing marked comment to the new answer, reason, and next step and adds no second marked comment

### Requirement: Ready draft gets no reason comment
The watch row MUST post no draft-readiness comment when `draft_readiness` answers `READY`.

#### Scenario: Ready draft posts no reason comment
- **WHEN** a plan draft has passing checks and `draft_readiness` returns `READY`
- **THEN** the row marks the draft ready and posts no draft-readiness comment

### Requirement: Watch computes and reports review-due bot pull requests

`review_due(state)` SHALL return `True` for an open bot pull request, a draft or not, whose `verdict(state)` is `PRVerdict.READY` and whose head no review judged. It SHALL return `False` when a live unit, a stop or an owner label holds it. `watch_round` SHALL report each due pull number in `WatchRoundResult.review_due`, but not a plan draft that was never ready and that `due_jobs` gives to `implement`.

#### Scenario: Pure predicate and watch round identify due reviews while holding mergeable and fix-implementation PRs

- **WHEN** `review_due` evaluates green bot pull requests that are ready, draft, judged on this head, judged on an earlier head, labeled with no judged head in the mode `plan`, claimed and stopped
- **THEN** `review_due` returns `True` only for the ready one, the draft and the ones judged on an earlier head

### Requirement: The watch row reads an item again before it marks its plan ready
Right before it marks a plan draft ready, the watch row SHALL read the item from GitHub again. It SHALL leave the draft, and record no `stage.ready`, when a runner Job that no round reported holds the item or `stage.job` checks it out.

#### Scenario: A Job takes the item after the row read the items
- **WHEN** a green plan draft is ready by its checks, and an implement Job or a stage Job takes its item after the row read the items
- **THEN** the row sends no `gh pr ready` and records no `stage.ready`

### Requirement: Staged effort items keep one path via due_jobs
`watch` SHALL query `due_jobs` for Staged plan drafts and SHALL send no ready request when `due_jobs` names `implement` for that item head (`#5505`). For a Staged bug item with no effort, `watch` SHALL use the effort that the next implement round writes from the size of the plan.

#### Scenario: Effort item stays draft
- **WHEN** `due_jobs` names `implement` for a Staged item head with passing checks
- **THEN** `watch_round` sends 0 ready requests and leaves `stage.ready` unset

#### Scenario: A green plan of a bug item with no effort
- **WHEN** the checks of the plan draft of a Staged bug item pass before an implement round gives the item an effort, and the plan has 4 tasks
- **THEN** `watch_round` sends 0 ready requests

#### Scenario: A green plan with more than 20 tasks and no effort
- **WHEN** the same plan has 25 tasks
- **THEN** `watch_round` marks the plan draft ready for G1

### Requirement: GraphQL hold retries with exit code 75
`watch` and `ready` SHALL raise with exit code `75` (`CONST_EXIT_TEMPFAIL`) and write no further item marks or conflict/status updates when a ready or draft write fails with a temporary error (`#5505`). A temporary error is a rate limit, an HTTP 5xx, or an error with no HTTP status whose message names a wait, a timeout, a request with no answer or an internal error of the GraphQL API. The word `graphql` and the digits of a pull request number SHALL NOT make an error temporary (#11316).

#### Scenario: Hold error exits 75
- **WHEN** `mark_draft` fails with a GraphQL hold or rate-limit error
- **THEN** the error carries `exit_code == 75` and `watch.cycles` stays unchanged

#### Scenario: Temporary error exits 75
- **WHEN** `gh pr ready` fails with a rate limit, an HTTP 502, 503 or 504, a timeout, a lost connection, or `GraphQL: Something went wrong while executing your query`
- **THEN** `mark_ready` raises with `exit_code == 75`

#### Scenario: Permanent error exits 1
- **WHEN** `gh pr ready` fails with `GraphQL: Resource not accessible by integration (markPullRequestReadyForReview)`, `GraphQL: Pull request is closed`, HTTP 401 or HTTP 403
- **THEN** `mark_ready` raises with `exit_code == 1`

#### Scenario: The number of the pull request holds the digits of a status
- **WHEN** GitHub answers the read of the head of pull request 15029 with HTTP 422
- **THEN** `mark_ready` raises with `exit_code == 1`

### Requirement: Keep a passed run in the GraphQL rollup
The watch row SHALL keep the passed run of a check name when a newer run of the same name is skipped.

#### Scenario: A passed run and a newer skipped run
- **WHEN** the check-run nodes of a head hold a run of Fail-to-Pass Check with conclusion `success` and a newer run of Fail-to-Pass Check with conclusion `skipped`
- **THEN** `_latest_contexts` returns the node of the passed run and no node of the skipped run.

### Requirement: A commit status that the App cannot read is no check
GitHub gives `null` in the rollup for a commit status, because the App has no permission for statuses. The `watch` row SHALL leave out such a node, as the REST read does, for a pull request of the roadmap and for each other open pull request.

#### Scenario: A commit status beside check runs
- **WHEN** the rollup of a pull request of Renovate and the rollup of a green plan draft each hold a passed check run and a `null` node
- **THEN** the round handles each pull request and marks the plan draft ready

#### Scenario: A commit status with no check run
- **WHEN** the rollup of a plan draft holds only a `null` node
- **THEN** the row reads the head as "no checks reported" and does not mark the draft ready

### Requirement: Keep a passed run on the REST read
The watch row MUST pass the names of the checks that hold a passed run to `read_check_runs` when it reads the check runs of a head over REST.

#### Scenario: REST read with a passed run and a newer skipped run
- **WHEN** the watch row reads a head over REST, and the head holds a passed run and a newer skipped run of Fail-to-Pass Check
- **THEN** the `keep_passed` argument that the row gives to `read_check_runs` holds `Fail-to-Pass Check`, and the row judges the check as passed.

### Requirement: The newest failed run wins
The watch row MUST judge the newest failed run of a check name, and not an older passed run of that name.

#### Scenario: A passed run and a newer failed run
- **WHEN** the check-run nodes of a head hold a run of Check A with conclusion `success` and a newer run of Check A with conclusion `failure`
- **THEN** `_latest_contexts` returns the node of the failed run and no node of the passed run.

### Requirement: A skipped run with no passed run stays skipped
The watch row MUST judge a check as skipped when its only run on the head is skipped.

#### Scenario: A skipped run with no passed run
- **WHEN** the check-run nodes of a head hold one run of Check B with conclusion `skipped` and no passed run of Check B
- **THEN** `_latest_contexts` returns the node of the skipped run.

### Requirement: The row turns off an armed auto-merge of a held pull request

For each open pull request of an item whose title is not a plan and whose change folder holds an unfinished step before the merge, the row `watch` SHALL turn off auto-merge when the pull request has it armed, and SHALL make no merge request. The row SHALL identify a plan pull request by its title, as `devops pr check-readiness` does (`docs(spec): plan #<issue> <summary>`), and not by the item record. It SHALL read the gate again on each round while the pull request has auto-merge armed.

#### Scenario: An armed auto-merge is turned off

- **WHEN** a round reads an open delivery pull request of an item whose change holds an unfinished step before the merge, with auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation for the node id of the pull request, posts one comment that names the step, and sends no `mergePullRequest` request

#### Scenario: Delivery on a recorded plan pull request

- **WHEN** a round reads an open pull request whose title does not name a plan, whose item record names the pull request and branch as its plan, whose change holds the unfinished step `Run the live move`, and which has auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation, posts one comment that names `Run the live move`, and sends no `mergePullRequest` request

#### Scenario: Delivery without a plan record

- **WHEN** a round reads an open delivery pull request whose item has no plan record, whose change holds an unfinished step before the merge, and which has auto-merge armed
- **THEN** the row sends one `disablePullRequestAutoMerge` mutation, posts one comment that names the step, and sends no `mergePullRequest` request

#### Scenario: A plan pull request

- **WHEN** a round reads the plan pull request of an item whose title is `docs(spec): plan #1 the change`, whose change holds an unfinished step before the merge, with auto-merge armed
- **THEN** the row sends no mutation and posts no comment

#### Scenario: The gates agree

- **WHEN** the watch row and `devops pr check-readiness` judge the same pull request title and item record, once with a delivery title and once with a title `docs(spec): plan #1 the change`
- **THEN** both hold the delivery title and neither holds the plan title

#### Scenario: A gate read that fails

- **WHEN** the compare read of a delivery pull request fails, and the pull request has auto-merge armed
- **THEN** the row turns off auto-merge and posts one comment that names the error

### Requirement: The row keeps one comment that names each step

The row SHALL keep one comment marked `<!-- devops roadmap pre_merge -->` that names each unfinished step, SHALL edit it in place, and SHALL post no second one. It SHALL judge each head once, keeping the head it judged in the ledger field `pre_merge_head`.

#### Scenario: Two unfinished steps in one comment

- **WHEN** the change holds the two unfinished steps `Run the live move` and `Pending a person: move the volume of the database` before the merge
- **THEN** the row posts one comment whose body holds both texts, and no second comment

#### Scenario: A new head with the steps ticked

- **WHEN** the row judged a head that held an unfinished step, and the next head of the same pull request ticks it
- **THEN** the row posts no comment for the new head and sends no mutation

#### Scenario: The same head in two rounds

- **WHEN** the row judges the same head in two rounds, and auto-merge is not armed
- **THEN** the row reads the gate once and posts one comment

### Requirement: The watch row sends a plan that names a workflow file to G1
When `due_jobs` names `implement` for a Staged item head, the watch row SHALL read the `tasks.md` of the plan at the head of the plan pull request and SHALL give `plan_names_workflow` to `due_jobs`. When the plan names a workflow file by the rule of "Workflow files of a plan follow the Changes line", the row SHALL mark the green plan draft ready for G1. The row SHALL read no `tasks.md` for a plan that `due_jobs` does not send to `implement`.

#### Scenario: An effort item whose plan names a workflow file
- **WHEN** a Staged item inside the effort pass has a green bot plan draft whose `tasks.md` at its head names `.github/workflows/example.yml`
- **THEN** `watch_round` marks the plan draft ready and records `stage.ready`

#### Scenario: An effort item whose plan names no workflow file
- **WHEN** the `tasks.md` at the head names no workflow file
- **THEN** `watch_round` sends 0 ready requests and leaves `stage.ready` unset

### Requirement: The watch row leaves a plan that it cannot read to implement
When GitHub gives no answer to the read of the plan at the head, the watch row SHALL log a WARNING, leave the plan draft to `implement` for that round, and go on with the next pull request of the round. `implement` reads the plan again and holds an item whose plan is not merged and names a workflow file.

#### Scenario: A plan that GitHub cannot read
- **WHEN** GitHub answers the read of the change folders at the head of a green effort plan draft with HTTP 502, and a second plan draft follows in the same read
- **THEN** `watch_round` raises no error, sends no ready request for the first plan draft, marks the second plan draft ready and runs `run_fix_checks_round`

### Requirement: The watch row skips a plan pull that moved or closed before the mark
Before it judges a plan draft, the watch row SHALL read the fresh status of the pull request once, compare it with the head of the round read, and give it to `read_ready_draft`. When the pull request is not an open draft, or its head is not the head of the round read, the row SHALL log the skip at INFO, send no `gh pr ready`, keep no `ready_head` for it, and go on with the next pull request of the round.

#### Scenario: A plan draft whose head moved before the mark
- **WHEN** the round read gives a green bot plan draft at head A with a ready verdict, the fresh status gives head B, and a second pull request follows in the same read
- **THEN** `watch_round` raises no error, runs no `gh pr ready` for the first pull request, marks the second pull request ready and runs `run_fix_checks_round`

#### Scenario: A plan draft that merged before the mark
- **WHEN** the round read gives a green bot plan draft at head A with a ready verdict, and the fresh status gives `state: closed`, `merged: true`, `draft: false` and head A
- **THEN** `watch_round` raises no error, runs no `gh pr ready` for the first pull request, marks the second pull request ready and runs `run_fix_checks_round`

### Requirement: The watch row sends only a plan draft to its ready path
The watch row SHALL send a plan pull request to its ready path only when the round read gives a draft, as it does for a delivery.

#### Scenario: A plan pull that is already ready
- **WHEN** the round read gives a green bot plan pull request with `isDraft: false` and a ready verdict
- **THEN** the row reads no draft for it and runs no `gh pr ready`

### Requirement: A moved head stops only the mark of its pull request
`_check_head` SHALL raise `HeadMovedError` on a moved head. The ready path and the draft path of the watch row SHALL catch `HeadMovedError`, log the skip at INFO, and go on with the next pull request. `mark_ready`, `mark_draft` and `devops roadmap step ready` SHALL still raise on a moved head.

#### Scenario: A ready bot pull request whose head moved before the draft mark
- **WHEN** the round read gives a ready bot pull request with a failed required check at head A, the head check gives head B, and a second such pull request follows
- **THEN** `watch_round` raises no error, runs no `gh pr ready --undo` for the first pull request and adds no cycle, makes the second pull request a draft and runs `run_fix_checks_round`

#### Scenario: A plan draft whose head moved at the ready mark
- **WHEN** the fresh status of a green plan draft gives the head of the round read, and the head check of `mark_ready` gives a new head
- **THEN** `watch_round` runs no `gh pr ready` for that plan draft, records no `stage.ready`, and goes on with the next pull request and `run_fix_checks_round`

#### Scenario: A moved head in another caller
- **WHEN** `mark_draft` or `devops roadmap step ready` runs with an expected head that is not the remote head
- **THEN** it raises `HeadMovedError`, which is a `RoadmapImplementError`

### Requirement: The watch row starts a fix-conflict Job for trusted same-repo conflicts
The watch row SHALL start one `fix-conflict` Job through `job_launcher` when `due_steps` returns `DueStep.FIX_CONFLICT` for a trusted same-repo PR targeting the default branch, with no live unit, no stopped item, no due mark, and no conflict comment. Non-roadmap PR conflict outcomes SHALL persist in `watch.json`. Forks, untrusted authors, and stopped items SHALL get neither a comment nor a Job.

#### Scenario: An unclaimed bot pull request with a conflict starts a Job
- **WHEN** `watch_round` evaluates a bot pull request with `PRVerdict.CONFLICT` while `roadmap.fix_conflict.mode` is `on`
- **THEN** the launcher creates one `devops-cli-runner` Job named from `RepoRef.unit_name(FIX_CONFLICT, "<pr>:<base>:<head>", item)` using the row of the fix-conflict Job (`runner_size`, 1 CPU with 512Mi) and args holding `roadmap step fix-conflict` with `--pull N` and `--confirm`

#### Scenario: A second create of the same conflict unit returns 409
- **WHEN** the launcher attempts to create a `fix-conflict` Job whose `<pr>:<base>:<head>` unit already exists
- **THEN** `ClusterJobExistsError` (`409`) is handled as `existed` and the cluster retains one Job

#### Scenario: Trusted person, claimed, and non-roadmap pull requests start a Job
- **WHEN** a same-repo pull request from a trusted person, a claimed bot pull request, or a non-roadmap same-repo pull request targeting the default branch has `PRVerdict.CONFLICT`
- **THEN** each starts one `fix-conflict` Job without converting ready person or claimed pull requests to draft and without posting any conflict comment

#### Scenario: Fork, untrusted, and stopped pull requests get no Job and no comment
- **WHEN** a fork pull request, a pull request from an untrusted external author, or a pull request of a stopped item has `PRVerdict.CONFLICT`
- **THEN** the watch row posts zero conflict comments and creates zero Jobs

#### Scenario: Plan mode writes zero GitHub requests
- **WHEN** `watch_round` launches a `fix-conflict` unit with `roadmap.fix_conflict.mode` set to `plan`
- **THEN** zero GitHub write requests occur and the Job args omit `--confirm`

#### Scenario: Workflow documentation and glossary describe the fix-conflict Job
- **WHEN** `docs/ROADMAP_WORKFLOW.md` and `CONTEXT.md` describe conflict handling and Step jobs
- **THEN** they state that the watch row starts a `fix-conflict` Job from its due predicate with no due mark

### Requirement: The watch row posts no merge conflict comment
The watch row SHALL NOT post or edit merge conflict comments on open pull requests. Conflicting same-repo pull requests from trusted authors and bots SHALL route to `fix_conflict` instead, and forks, untrusted authors, and stopped items SHALL get neither a comment nor a `fix-conflict` Job.

#### Scenario: A conflicting person pull request gets no conflict comment
- **WHEN** a same-repo pull request from a trusted person has a merge conflict with the default branch
- **THEN** the row posts zero conflict comments and queues one `fix-conflict` Job

#### Scenario: A legacy watch ledger with commented_head still loads
- **WHEN** `watch.json` on disk holds an entry with `commented_head`
- **THEN** `WatchLedger.read` loads the ledger cleanly and ignores the legacy key

### Requirement: Watch row collects closed pull requests with a review.discard mark

When a roadmap item holds a `review.discard` mark `<pull>:<head>` and GitHub reports pull request `<pull>` as closed, unmerged, and at head `<head>`, the watch row SHALL include `<pull>` in `WatchRoundResult.review_due` and record its `ReviewDue` entry so `run_review_round` launches at most one review Job `review-<pull>-<head>` for that pull number and head without creating duplicate Jobs on repeated rounds.

#### Scenario: Watch round collects a closed discarded pull request
- **WHEN** a watch round runs with zero open pull requests and an item holding `review.discard` for closed, unmerged pull request `<pull>` at `<head>`
- **THEN** `WatchRoundResult.review_due` includes `<pull>`

#### Scenario: Review launcher creates one Job and skips duplicates across rounds
- **WHEN** `watch_round` or `run_review_round` runs twice for the same closed pull request `<pull>` and head `<head>`
- **THEN** exactly one review Job `review-<pull>-<head>` is created

### Requirement: Review row in the jobs table

The jobs table in `docs/roadmap/jobs.md` SHALL include a `review` row naming its Job pattern (`review-<pull>-<head>` from CronJob `devops-cli-runner`), due trigger (`WatchRoundResult.review_due`), mode setting (`roadmap.review.mode`), and detail reference (`src/devops_cli/roadmap/review_row.py`, `docs/ROADMAP_WORKFLOW.md`).

#### Scenario: The review row is present in docs/roadmap/jobs.md
- **WHEN** `git grep -n '^| review ' -- docs/roadmap/jobs.md` runs
- **THEN** the matched row names `review-<pull>-<head>`, `devops-cli-runner`, `WatchRoundResult.review_due`, and `roadmap.review.mode`

### Requirement: The reviews of a head decide its ready mark
In mode `on` of `roadmap.review.mode`, the watch row SHALL mark an unclaimed pull request of the App ready only when `review.key` names its head and `verdict/mergeable` is its only verdict label.

#### Scenario: A green draft with no review
- **WHEN** a green delivery draft of the App has no `review.key`
- **THEN** `WatchRoundResult.review_due` holds it, and the row does not mark it ready

#### Scenario: A plan of another author
- **WHEN** a green plan pull request in the mode `on` has an author that is not the App
- **THEN** the row starts no review Job for it in any round

### Requirement: A head whose reviews ask for a fix gets a fix unit or stops
For a green head whose reviews ask for a fix, the watch row SHALL start a fix-checks Job with the check `roadmap review`. The row SHALL stop the item of a draft instead when no unit can repair it: that unit ended with no repair, `roadmap.fix_checks.mode` is not `on`, `roadmap.review.rounds` failed rounds are spent, or the verdict is a discard or issue changed. The stop SHALL clear `review.rounds`, so a retry of a person starts the rounds again.

#### Scenario: A head that needs a fix
- **WHEN** the reviews of the head of a green draft gave needs fix and one failed round is counted
- **THEN** the row starts one fix unit with the check `roadmap review`

#### Scenario: No round is left
- **WHEN** the reviews of the head of a green draft gave needs fix and 3 failed rounds are counted
- **THEN** the item is Blocked with one stop comment that names the reviews, and the row starts no fix unit

#### Scenario: The verdict issue changed
- **WHEN** a green draft holds `verdict/issue-changed` from the reviews of its head
- **THEN** the step `stop` is due and no fix unit starts

### Requirement: A head stops its item once for its reviews
The row SHALL stop an item once for a head (`review.stopped`), and only while the item holds the pull request as its plan or its delivery. After the stop is cleared, the head SHALL get new reviews when the implement Job ended at the draft again, or at once for a plan.

#### Scenario: A person answers the stop
- **WHEN** a person returns the item of a delivery, or asks for a retry whose implement Job did not start
- **THEN** the row does not stop the item again and starts no review of that head

#### Scenario: A person clears the stop of a plan
- **WHEN** a person returns the item of a plan or clears its stop, and the plan pull request stays open
- **THEN** the head gets new reviews, and they can stop the item once more

### Requirement: A head is judged when the record and a label say so
In the mode `on`, a head SHALL count as judged only when `review.key` names it and a verdict label is on the pull request. In the mode `plan`, a verdict label with no review SHALL also hold the review.

#### Scenario: A label with no record
- **WHEN** a green draft holds `verdict/mergeable` and its `review.key` is empty in the mode `on`
- **THEN** its reviews are due, and the row does not mark it ready

### Requirement: A review Job with no verdict gets a limited number of others
The watch row SHALL count the review Jobs of a head in `review.tries`. It SHALL start the next Job, with a name of its own, 3600 seconds after the start of a Job that gave no verdict. After 3 Jobs with no verdict, it SHALL stop the item of a draft with a comment that says that the draft has no review.

#### Scenario: Three review Jobs give no verdict
- **WHEN** three review Jobs of the head of a green draft end with no verdict
- **THEN** the item is Blocked with one stop comment of the class `provider`, and the row starts no fourth Job

### Requirement: A branch with a commit by a person gets no fix unit
The watch row SHALL start no fix-checks Job and no fix-conflict Job for a pull request whose head branch holds a commit past the default branch by an author other than the login of the App (`service.github_app.bot_login`). It SHALL decide this before it creates a Job, for the pull request of an item and for a same-repo pull request that has no roadmap item. A clean merge by a person SHALL NOT count as such a commit.

#### Scenario: A failed check on a branch with a commit by a person
- **WHEN** the watch row evaluates a bot pull request with a failed check of a fix class whose head branch holds a commit by a person
- **THEN** `due_steps` returns no `fix_checks` step for it, the row queues no fix-checks unit, and it creates no Job

#### Scenario: A conflict on a branch with a commit by a person
- **WHEN** the watch row evaluates a trusted same-repo pull request with a merge conflict whose head branch holds a commit by a person
- **THEN** `due_steps` returns no `fix_conflict` step for it, the row queues no fix-conflict unit, and it creates no Job

#### Scenario: A conflicting pull request that has no roadmap item
- **WHEN** the watch row evaluates a conflicting same-repo pull request that closes no item whose head branch holds a commit by a person
- **THEN** the row queues no fix-conflict unit and creates no Job

#### Scenario: A branch read that fails
- **WHEN** the read of the head branch of a pull request whose fix unit would be due fails
- **THEN** the row logs a WARNING, keeps the fix unit, and starts the Job, which the guard of its `prepare` container still judges

### Requirement: One comment that says why no fix round runs
When the watch row skips a fix unit for a commit by a person, it SHALL post one pull-request comment with the marker `<!-- devops roadmap watch person-branch -->` that names the branch and the author. The row SHALL keep one such comment on the pull request and SHALL post no second one.

#### Scenario: The first evaluation of a person's branch
- **WHEN** the watch row skips a fix unit for a branch whose commit is by a person, and the pull request holds no comment with that marker
- **THEN** the row posts one comment that names the branch and the author, and creates no Job

#### Scenario: A later evaluation of the same branch
- **WHEN** a later round of the watch row finds the comment that names the same branch and author
- **THEN** the row posts no second comment and creates no Job

#### Scenario: Another person commits to the branch
- **WHEN** a later round of the watch row finds the comment of the branch and the branch now holds the commit of another author
- **THEN** the row edits that one comment to name the new author, and posts no second one

### Requirement: An App-only branch keeps its fix round
The watch row SHALL keep the fix-checks and the fix-conflict step for a pull request whose head branch holds no commit past the default branch by an author other than the login of the App, and it SHALL post no comment about the branch for it. A branch whose commits are the App's and clean merges by a person SHALL keep both steps.

#### Scenario: A branch with a commit of the App only
- **WHEN** the watch row evaluates a bot pull request with a failed check of a fix class whose head branch holds one commit by the App
- **THEN** the row queues the fix-checks unit, creates its Job, and posts no comment about the branch

#### Scenario: A branch with a commit of the App and a clean merge by a person
- **WHEN** the head branch holds a commit by the App and a merge commit by a person that changed no file by hand
- **THEN** the row queues the fix unit as before the change, and the guard of the Job's `prepare` container accepts the branch

#### Scenario: A branch with no commit past the default branch
- **WHEN** the head branch holds no commit past the default branch
- **THEN** the row queues the fix unit as before the change

### Requirement: The watch row and the prepare guard share the branch-author rule
The watch row SHALL read the branch authors with the function that the guard of the fix Jobs' `prepare` container reads, and it SHALL pick the author that is not the App with the same predicate as that guard. `check_authors` and the selection of `implement` SHALL call that one predicate.

#### Scenario: The watch row and the guard agree on both branches
- **WHEN** a test judges a branch with a commit by a person and a branch with a commit by the App and a clean merge by a person
- **THEN** the watch row and the guard give the same answer on whether each branch has a commit by a person

### Requirement: A stop after a fix round names the class of the last round
When the last round of the fix-checks unit of the head had a failure class, the stop of a delivery draft for a failed check or for the reviews SHALL have that class, and its comment SHALL say that the last fix round ended with that class and pushed no change. The comment SHALL also name the action left of that class in `ACTION_BY_CLASS`, such as `raise_limit` for `oom`. A lost round SHALL give no stop while an attempt of its unit is left.

#### Scenario: The model gateway ended each round
- **WHEN** each fix round of a head whose reviews ask for a fix, or whose `Tests & Coverage` check failed, ends `failed` with the class `provider`
- **THEN** the item stays In Review until the last attempt ended, and the stop then has the class `provider`, and its comment names `provider` and does not say that the last fix changed nothing

#### Scenario: The agent used its limit
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with the class `limit_reached`
- **THEN** the item gets one stop with the class `limit_reached`, after one attempt

#### Scenario: The agent changed nothing
- **WHEN** the fix round of a head whose reviews ask for a fix ends `failed` with no class
- **THEN** the item gets one stop with the class `no_change_in_fix`

#### Scenario: A cancelled check after a fix round
- **WHEN** a fix round of the head ended `failed` with a failure class, a newer run of the check is cancelled, and the item spent its cancel try
- **THEN** the item gets one stop with the class `ci_infra`

#### Scenario: A unit that ended for its memory stops the item
- **WHEN** the fix-checks unit of a failed check of a delivery draft ended with the outcome `none` and the class `oom`, and the watch row stops the item
- **THEN** the item is Blocked with the class `oom`, and its stop comment names `oom` and `raise_limit`

### Requirement: A retry gives a draft with a failed check back to the watch row
With no stop and no runner Job on the item, its draft of `implement.pr` with no owner label SHALL be a delivery draft while a check failed or was cancelled, but not when `implement.result` is `yielded`. `implement: retry` gives it back to the row. The implement Job leaves out such a draft, so the row SHALL stop it when no unit repairs the check, after the one try of a cancelled or failed `ci_infra` check. A conflict SHALL start the fix-conflict unit that the retry restarted.

#### Scenario: The unit ends again after a retry
- **WHEN** `implement: retry` cleared the stop for a failed check, and each new attempt of the unit of the head and the check ends `failed` with the class `provider`
- **THEN** the item is Blocked again with the class `provider` and a new stop comment, and the next `implement: retry` starts the unit again

#### Scenario: A new head after a retry
- **WHEN** a person or the restarted unit pushes a new head after `implement: retry`, its `Tests & Coverage` check fails, and its last fix round ends `failed`
- **THEN** the item is Blocked again with a new stop comment, and with the class of that round, or `test` for a round with no class

#### Scenario: A retry of a stop whose Job left no result
- **WHEN** `implement: retry` cleared a stop of the kind `job`, so `implement.result` is empty or `skipped`, and each fix round of the failed `Tests & Coverage` check ends `failed` with the class `provider`
- **THEN** the item is Blocked again with the class `provider` and one new stop comment

#### Scenario: A branch with a commit by a person after a retry
- **WHEN** `implement: retry` cleared the stop, the `Tests & Coverage` check of the head fails, and the head branch holds a commit by a person
- **THEN** the row creates no fix Job and does not stop the item, and the one comment on the pull request says why no fix round runs

#### Scenario: A Job runs or waits after a retry
- **WHEN** after `implement: retry` the fix-checks Job of the failed check runs or waits on a model place, or an implement Job of the item runs, waits or has no report
- **THEN** the row does not stop the item

#### Scenario: A retry before the report of the last Job
- **WHEN** the step recorded the end of its round, the row stopped the item, and the owner comments `implement: retry` while the fix-checks Job still runs
- **THEN** the item gets no stop while that Job runs, and it is Blocked again after the row reported that Job

#### Scenario: A check that no unit takes after a retry
- **WHEN** `implement: retry` cleared the stop, and a check of the head is cancelled, is a failed check of class `ci_infra`, or is a failed check of a class that a fix-checks Job repairs with no unit that owns it
- **THEN** a cancelled check or a failed check of class `ci_infra` gets one new try first and the item stops with the class `ci_infra` when that check fails or is cancelled again on that new head, while a failed check of a class that a fix-checks Job repairs stops the item in that round with the class of the check

#### Scenario: A green draft with a conflict after a retry
- **WHEN** `implement: retry` cleared the stop, the checks of the head pass, and the draft has a conflict with its base
- **THEN** the row does not stop the item, and the implement Job takes that draft when its branch holds only commits of the App

#### Scenario: A conflict and a failed check after a retry
- **WHEN** `implement: retry` cleared the stop, the head of a delivery draft has a conflict and one failed required check, and its fix-conflict unit ended without resolving
- **THEN** two watch row rounds create one new fix-conflict Job for that head and do not stop the item again

### Requirement: A defects record holds the ready step
The watch row SHALL NOT return `DueStep.READY` for a green draft whose current head has an open `defects` review record.

#### Scenario: Green draft with a defects record
- **WHEN** a test on the GitHub API fake reads a `defects` review record for the head of a green bot draft with the label `verdict/mergeable` and calls `due_steps` on its state
- **THEN** `due_steps` returns no `DueStep.READY` for the pull request

#### Scenario: Green draft with no review record
- **WHEN** a test on the GitHub API fake reads no review record for the head of a green bot draft with the label `verdict/mergeable` and calls `due_steps`
- **THEN** `due_steps` returns `DueStep.READY`

### Requirement: A clean record lets the row judge the head again
The watch row SHALL read the review records of a green draft only. When a record holds the head, the row SHALL log each open lens, SHALL post no comment and SHALL NOT count the head as judged. After a later `clean` record of each open lens, the row SHALL judge the same head again.

#### Scenario: A record that appears between the read and the ready mark
- **WHEN** the first read of the round returns no record, and the read before the ready mark returns a `defects` record for the head
- **THEN** the row leaves the pull request a draft and posts no comment, and the round after a `clean` record of that lens marks the same head ready

#### Scenario: A record that only the ready path of a delivery reads
- **WHEN** the ready path of the step `fix-checks` reads a `defects` record that the row did not read, and the read of the next round fails
- **THEN** the round after a `clean` record of that lens marks the same head ready

#### Scenario: A ready pull request
- **WHEN** a green pull request of the Service is not a draft
- **THEN** the row sends no read of its comments

### Requirement: A watch-row stop logs the result line of the recorded role
When the watch row stops an item for an unowned draft, it SHALL write one `stopped` result line with `row=watch` and the pull request in `pull` for `stage` when the item records the pull request as its plan and not as `implement.pr`, and for `implement` with `step=pull_request` and `error=none` otherwise. It SHALL write no result line of the other job.

#### Scenario: A plan draft whose review fix rounds are used up
- **WHEN** the watch row stops an open plan draft whose reviews end with `ReviewNext.STOP` or `ReviewNext.GIVE_UP` after its review fix rounds are used up, and the item does not record the pull request as `implement.pr`
- **THEN** the round writes one `job=stage` `result=stopped` line with `row=watch`, `pull` set to the plan pull request and the failure class, and no `job=implement` result line for the item

#### Scenario: A delivery draft on the plan branch
- **WHEN** the watch row stops a delivery draft whose item records its pull request as `implement.pr`, including when the item also records that pull request as its plan
- **THEN** the round writes one `job=implement` `result=stopped` line with the failure class, `pull`, `row=watch`, `step=pull_request` and `error=none`, and no `job=stage` result line

### Requirement: A stopped watch round records no step that it did not make
When `AttemptKilled` stops the row `watch` during a step of a pull request, the row SHALL restore
the ledger entry of that pull request to the value it had before the round updated it, or remove
the entry when there was none, and SHALL propagate `AttemptKilled`. The ledger SHALL keep no step
mark or failed-head backoff from the interrupted round, so the next round makes the step.

#### Scenario: SIGTERM during the change to a draft
- **WHEN** a test runs `watch_round` with a fake GitHub, a ready bot pull request has a failed
  check, and `AttemptKilled` is raised in `mark_draft` for that pull request
- **THEN** `AttemptKilled` propagates, the ledger holds the entry from before the round, and the
  next round calls `mark_draft` again and changes the pull request to a draft

#### Scenario: SIGTERM during the pre-merge hold comment
- **WHEN** a test runs `watch_round` with a fake GitHub, an open delivery pull request has an
  unfinished step before the merge, and `AttemptKilled` is raised when the row writes the hold
  comment
- **THEN** `AttemptKilled` propagates, the ledger holds the entry from before the round, and the
  next round reads the gate and writes the hold comment

### Requirement: A DevOpsCLIError of a watch step rolls back the ledger entry
When a step of a pull request raises `DevOpsCLIError`, the row `watch` SHALL restore the ledger
entry of that pull request to the value it had before the round updated it, or remove the entry
when there was none, and SHALL propagate the error.

#### Scenario: A due step raises DevOpsCLIError
- **WHEN** a test runs `watch_round` with a fake GitHub and `DevOpsCLIError` is raised in
  `_apply_due_steps` for that pull request
- **THEN** `DevOpsCLIError` propagates and the ledger holds the entry from before the round

### Requirement: A stopped watch poll restores the ledger entries of due fix checks
When a poll of the row `watch` ends with an exception, the row SHALL restore the ledger entry of
each pull request in the due fix-checks list to the value it had before the round, or remove the
entry when there was none, before it writes the ledger, and SHALL propagate the exception. The
ledger SHALL keep no failed-head backoff or step mark from the stopped poll for those pull
requests.

#### Scenario: Stop signal while the row evaluates a second pull request
- **WHEN** pull request A has a failed check and a due `fix_checks` step, the round records a
  `failed` entry with `next_read_at` for A before the poll stops while the row evaluates pull
  request B, and the ledger held a previous entry for A
- **THEN** the written ledger holds A's entry from before the round, with no new `next_read_at`
  and no `failed` verdict from the stopped round

#### Scenario: Previous step marks and next_read_at survive a stopped poll
- **WHEN** pull request A has a prior `WatchLedgerEntry` with `ready_head` and `next_read_at` set,
  and the interrupted poll records a new `failed` entry for A before the exception
- **THEN** the written ledger keeps the prior `ready_head` and `next_read_at` values for A

### Requirement: The next watch round starts the fix-check Job of a restored pull request
After a stopped poll restores the ledger entry of a pull request with a due `fix_checks` step, the
next watch round SHALL evaluate that pull request without the failed-head backoff of the stopped
poll and SHALL start its `fix_checks` Job.

#### Scenario: Next round evaluates the pull request with no backoff entry
- **WHEN** the next round evaluates pull request A with the same failed check, a due `fix_checks`
  step, and no `next_read_at` backoff in the ledger
- **THEN** the round passes a `FixDue` entry for A to the fix-checks round and starts A's
  `fix_checks` unit

### Requirement: An uninterrupted watch poll keeps its ledger entries
When a watch poll completes without an exception, the row SHALL write the recorded verdict and
failed-head backoff of each evaluated pull request, with a 30-minute `next_read_at` for a failed
check and no `next_read_at` for a passed check.

#### Scenario: Poll completes with no stop signal
- **WHEN** the watch round evaluates pull requests with passed and failed checks and finishes
  without an exception
- **THEN** the written ledger holds `verdict: failed` with `next_read_at` 30 minutes ahead for the
  failed pull request and `verdict: ready` with no `next_read_at` for the passed pull request

### Requirement: A delivery draft gets one try for a cancelled check or a failed infrastructure check
The watch row SHALL give a delivery draft one new try before the stop when a check is cancelled or a failed check has class `ci_infra`. It SHALL push one empty commit on the head branch and write `implement.cancel_try` as `<pull>:<head sha>`, with no comment, Status or result line. A check that fails or is cancelled again on a later head SHALL stop the item with class `ci_infra` and a comment that names the try. A failed push SHALL stop it with no mark and no try in the comment.

#### Scenario: One cancelled check on a head with no try
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one check in the `CANCEL` bucket and no check in the `FAIL` bucket, and the record of the item holds no `implement.cancel_try`
- **THEN** the round sends one commit on the head branch of the pull request with the head as its parent and one update of the branch ref, writes `implement.cancel_try` as `<pull>:<head sha>`, posts no comment, writes no result line and leaves the Status In Review

#### Scenario: First failed infrastructure check on a head with no try
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one failed check of class `ci_infra`, no failed check of a class in `FIX_CHECK_CLASSES`, each other check passed, and the record of the item holds no `implement.cancel_try`
- **THEN** the round sends one commit on the head branch of the pull request with the head as its parent and one update of the branch ref, writes `implement.cancel_try` as `<pull>:<head sha>`, posts no comment, writes no result line and leaves the Status In Review

#### Scenario: The check is cancelled again on a later head
- **WHEN** a watch round reads a drafted delivery draft on a head that is not the head in its `implement.cancel_try` mark, and a check is in the `CANCEL` bucket
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit and no update of the branch ref

#### Scenario: The failed infrastructure check fails again on a later head
- **WHEN** a watch round reads a drafted delivery draft on a head that is not the head in its `implement.cancel_try` mark, and a check of class `ci_infra` is in the `FAIL` bucket with no failed check of a class in `FIX_CHECK_CLASSES`
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit and no update of the branch ref

#### Scenario: A cancelled check after the try of a failed infrastructure check
- **WHEN** the record of the item holds `implement.cancel_try` for an earlier head, and a watch round reads a later head whose checks hold a cancelled check and no failed check
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit, no update of the branch ref and no second mark

#### Scenario: A failed infrastructure check after the try of a cancelled check
- **WHEN** the record of the item holds `implement.cancel_try` for an earlier head, and a watch round reads a later head whose checks hold a failed check of class `ci_infra` and no failed check of a class in `FIX_CHECK_CLASSES`
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names the one new try, and sends no commit, no update of the branch ref and no second mark

#### Scenario: GitHub does not take the push
- **WHEN** a first cancelled check or a first failed check of class `ci_infra` of a delivery draft gets its try, and GitHub refuses the commit or the update of the branch ref
- **THEN** the round sets the Status Blocked and `implement.failure` to `ci_infra`, posts one stop comment that names no try, and writes no `implement.cancel_try`

#### Scenario: A failed check beside a cancelled check
- **WHEN** a watch round reads a drafted delivery draft whose checks hold one failed check of a class in `FIX_CHECK_CLASSES` and one cancelled check
- **THEN** the round follows the failed-check path of the item: it starts a fix-checks unit when the mode is `on` and the unit has not ended, else it stops the item with the class of the failed check, and it writes no commit and no `implement.cancel_try`

#### Scenario: A repeated round on the same head
- **WHEN** a second watch round reads the same head and the same cancelled check or the same failed check of class `ci_infra` after the first round wrote `implement.cancel_try` for that head
- **THEN** the round sends no commit, no update of the branch ref, no second `implement.cancel_try` write, no comment and no stop

### Requirement: The one new try adds nothing to a branch with a commit by a person
When the head branch holds a commit by a person, by the rule of the fix units, the watch row SHALL push no commit for the one new try and SHALL write no `implement.cancel_try`. The item SHALL stop in that round with the class `ci_infra`, and the comment SHALL name no try.

#### Scenario: A failed infrastructure check on a branch with a commit by a person
- **WHEN** a watch round reads a drafted delivery draft with a cancelled check or a failed check of class `ci_infra`, the record of the item holds no `implement.cancel_try`, and the head branch holds a commit by a person
- **THEN** the round sends no commit and no update of the branch ref, writes no `implement.cancel_try`, and sets the Status Blocked with the class `ci_infra` and one stop comment

### Requirement: A failed check of a fix-checks class keeps its path
The watch row SHALL keep the fix-checks path for a failed check whose class is in `FIX_CHECK_CLASSES`, also when a failed check of class `ci_infra` is on the same head. It SHALL record no try and start no new head. When no fix-checks unit owns the failed check, the row SHALL stop the item with the class of that check.

#### Scenario: Tests and Coverage fails beside an infrastructure check
- **WHEN** a drafted delivery draft in mode `on` has a failed `Tests & Coverage` check and a failed check of class `ci_infra` on the same head
- **THEN** the row starts a fix-checks unit for `Tests & Coverage`, stops no item, records no `implement.cancel_try`, and sends no commit and no update of the branch ref

#### Scenario: An infrastructure failure precedes the fix-check failure in the rollup
- **WHEN** the rollup lists a failed check of class `ci_infra` before a failed `Tests & Coverage` check on a drafted delivery draft in mode `on`
- **THEN** the row starts a fix-checks unit for `Tests & Coverage`, stops no item, records no `implement.cancel_try`, and sends no commit and no update of the branch ref

### Requirement: A join gate does not prevent the try
The watch row SHALL ignore a failed join-gate check when another failed check is on the same head when it finds the cause of a failed check of class `ci_infra`. The join-gate table SHALL hold the fixed names of gates that only join other checks, with `CI gate` as its one entry. A failed join gate that is the only failed check SHALL keep its check path.

#### Scenario: CI gate fails beside an infrastructure check
- **WHEN** a drafted delivery draft has a failed `CI gate` check and a failed `K8s / Validate` check of class `ci_infra` on the same head, and the record of the item holds no `implement.cancel_try`
- **THEN** the row starts one try for `K8s / Validate` with one commit on the head branch and one update of the branch ref, writes `implement.cancel_try` for the head, posts no comment, starts no fix-checks unit and stops no item

#### Scenario: CI gate is the only failed check
- **WHEN** a drafted delivery draft has one failed `CI gate` check, no other failed or cancelled check, and the record of the item holds no `implement.cancel_try`
- **THEN** the row starts one try for `CI gate` with one commit on the head branch and one update of the branch ref, writes `implement.cancel_try` for the head, posts no comment and stops no item

### Requirement: The try adds no token permission
The try SHALL make its new head with the GitHub permissions that the Service token holds today. It SHALL use the existing push path for `contents: write` and SHALL send no request that needs `actions: write` or another new permission.

#### Scenario: The try sends no request for a new permission
- **WHEN** a test runs the try of a failed infrastructure check against the fake GitHub client
- **THEN** the round sends only the read of the head commit, the create of the new commit and the update of the branch ref, sends no Actions re-run request, and records the new head through the existing push path

### Requirement: A label that is not the recorded verdict has its own stop
When the verdict labels of a green draft are not the label of the recorded verdict of its head, the stop SHALL have the class `verdict_mismatch`. Its comment SHALL name the labels, the recorded verdict and the label that accepts the reviews. This SHALL NOT apply to a draft that holds `verdict/fix-implementation` and whose recorded verdict is needs fix.

#### Scenario: A person set another label than the reviews
- **WHEN** a green delivery draft holds `verdict/fix-implementation`, and the record of its head says mergeable
- **THEN** the item is Blocked with one stop comment that names `verdict/fix-implementation`, `mergeable` and `verdict/mergeable`, and the class is `verdict_mismatch`, not `no_change_in_fix`

#### Scenario: No fix round is left
- **WHEN** a green delivery draft holds `verdict/fix-implementation`, alone or with a second verdict label, the record of its head says needs fix, and no fix round is left
- **THEN** the stop has the class of its last fix round, or `no_change_in_fix`, and not `verdict_mismatch`

### Requirement: A GraphQL error that is not about a commit status uses the REST read
The `watch` row SHALL take the REST read of the open pull requests in the same round, and SHALL write one warning that names the error, when the answer to the open pull request query holds an error that is not the missing permission for a commit status. The row SHALL raise no `AttributeError` for such an answer.

#### Scenario: Partial answer with a resource-limit error
- **WHEN** the GraphQL fake answers one plan draft whose rollup holds a passed check run and a `null` check entry, with the error `RESOURCE_LIMITS_EXCEEDED`, and the REST fake answers the same draft
- **THEN** the round logs one warning that names `RESOURCE_LIMITS_EXCEEDED`, sends the REST read of the pull request, and marks the draft ready from the REST answer

### Requirement: The missing permission for a commit status keeps the GraphQL read
The `watch` row SHALL keep the answer valid and SHALL NOT take the REST read of the open pull requests when every error of the answer is the missing permission for a commit status: an error whose type is `FORBIDDEN` and whose path passes through `statusCheckRollup` of a commit node of the open pull request query.

#### Scenario: Only the commit-status permission error
- **WHEN** the GraphQL fake answers a green plan draft and one error with the type `FORBIDDEN` and a path through `statusCheckRollup`
- **THEN** the round marks the draft ready from the GraphQL node, reads no check runs with REST, and writes no warning that names the REST read

### Requirement: A GraphQL answer with null data uses the REST read
The `watch` row SHALL take the REST read of the open pull requests in the same round, and SHALL raise no `AttributeError`, when the answer to the open pull request query holds `data: null`.

#### Scenario: Answer with null data
- **WHEN** the GraphQL fake answers `data: null` and the REST fake answers an open plan draft
- **THEN** the round completes, sends the REST read of the pull request, and marks the draft ready from the REST answer
