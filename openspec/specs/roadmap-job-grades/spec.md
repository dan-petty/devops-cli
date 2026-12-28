# roadmap-job-grades Specification

## Purpose
The job grade of each roadmap workflow from the result line of each attempt in Loki: the grade table of the owner with one action for each grade, the ratio and its Wilson interval, and the report of `devops roadmap eval grades`.

## Requirements

### Requirement: The job grade is the floor of the ratio
The job grade of a workflow SHALL come from its attempts with `infra=false` in the window. Under 30 such attempts the grade SHALL be `too few`. With 30 or more, the grade SHALL be `100` when each attempt is a first pass, and else the highest floor that `p` reaches: `90` (0.90), `80` (0.80), `70` (0.70), `60` (0.60) or `<60`. The grade table SHALL live in one module, `roadmap/job_grade.py`.

#### Scenario: Too few attempts
- **WHEN** a workflow has 29 attempts, each a first-pass success
- **THEN** the grade is `too few`

#### Scenario: Each attempt a first pass
- **WHEN** a workflow has 30 attempts, each a first-pass success
- **THEN** the grade is `100`

#### Scenario: A line with no first-pass counts
- **WHEN** a workflow whose line has no count of fix rounds has 30 successes in 30 attempts
- **THEN** its first pass is not known and the grade is `90`

### Requirement: The report gives the point grade, the interval and the range
The report SHALL give the point grade of `p` at any count of attempts, the Wilson 95% interval of `p` from statsmodels, and the grades of the two bounds.

#### Scenario: 22 of 25 attempts
- **WHEN** a workflow has 22 successes in 25 attempts with `infra=false`
- **THEN** `p` is 0.88, the interval is [0.7004, 0.9583], the point grade is `80`, the range is `70` to `90`, and the grade is `too few`

### Requirement: An infrastructure cut counts in the share and not in the ratio
An attempt with `infra=true` SHALL count in the all-attempts ratio and in the infrastructure share, and not in `p`.

#### Scenario: An infrastructure cut
- **WHEN** a workflow has 22 successes in 25 attempts with `infra=false` and 1 attempt with `infra=true`
- **THEN** `p` is 0.88 and the infrastructure share is 0.0385

### Requirement: eval grades reads the result lines with metric instant queries
`devops roadmap eval grades` SHALL read the result lines with LogQL metric instant queries on `/loki/api/v1/query` of the Loki that `--loki-url` or `loki.url` names. `--repo` SHALL put a match of the repository in each query. `--dry-run` SHALL send no request and print each query.

#### Scenario: The dry run sends no request
- **WHEN** a person runs `devops roadmap eval grades --dry-run`
- **THEN** the command sends 0 requests and prints each LogQL query with the Loki address of `loki.url`

#### Scenario: Loki refuses a query
- **WHEN** Loki answers a query with HTTP 400 and no series-limit message
- **THEN** the report stops with `ServiceRequestError` and the status 400

### Requirement: The report gives the measures of each workflow and repository
For each workflow and repository the report SHALL give the counts, `p`, the interval and the grades, the first-pass ratio, the infrastructure share, the 3 largest failure classes, the action of the grade, the efficiency measures for a line with `tokens` and `seconds`, each version with 10 attempts or more, and the counts of 24 h and 6 h with the signals `broken` and `infra`. A job with no line SHALL get one row with no attempts.

#### Scenario: The report equals a hand count of recorded replies
- **WHEN** Loki answers each planned query with the recorded replies of `tests/fixtures/roadmap/job_grades/replies.json`
- **THEN** the row of each workflow and repository gives the counts, `p`, the interval, the grades, the top classes, the efficiency measures, the versions, the trend and the signals of the hand count

### Requirement: JSON gives one object for each workflow and repository
`devops roadmap eval grades --format json` SHALL print the report as one JSON object with the window, the repository of `--repo`, the Loki address and one object for each workflow and repository.

#### Scenario: The JSON report
- **WHEN** a person runs `devops roadmap eval grades --format json` on the recorded replies
- **THEN** the output is one JSON object whose `workflows` list has one object for each workflow and repository, with its grade

### Requirement: The docs generator writes the grade table into the job success page
`devops docs generate` SHALL write the grade table of `roadmap/job_grade.py` between the markers `<!-- JOB_GRADES_START -->` and `<!-- JOB_GRADES_END -->` of `docs/roadmap/job-success.md`, and `devops docs check` SHALL fail when the table on the page differs from the table of the code.

#### Scenario: A stale table on the page
- **WHEN** the block between the markers of the page holds another table
- **THEN** `devops docs check` names the page as out of date

### Requirement: The report reads the result lines of the Service and the Job pods, in both forms
Each query of `devops roadmap eval grades` SHALL select the containers `service`, `stage`, `prepare`, `publish` and `main` of `devops`, SHALL count only a line that starts with `roadmap job result:` after the parse, and SHALL parse a JSON line by its `message` field and an old plain line as it is. A plain line SHALL NOT make Loki refuse a query. The base of the queries SHALL be one constant that the dashboard and the recording rules use.

#### Scenario: A JSON line of the Service and a JSON line of a Job pod
- **WHEN** Loki holds one JSON line of the Service with `job=implement`, and one JSON line on stderr of a stage Job pod with `job=stage`, both with the result line in `message`
- **THEN** the report gives 1 attempt to each of `implement` and `stage`

#### Scenario: An old plain line of a Job pod
- **WHEN** Loki also holds one plain line on stderr of a stage Job pod with `job=stage`, from before the pod wrote JSON
- **THEN** the report counts it as one more attempt of `stage`

#### Scenario: A line in the log of a runner pod
- **WHEN** Loki also holds a plain result line in the container `runner` or `agent` of a Job pod
- **THEN** the report does not count that line

#### Scenario: A line of a scheduled step
- **WHEN** Loki holds one `failed` line of `grade_check` and one of `pages_health` in the container `main` of an Argo workflow pod
- **THEN** the report gives 1 attempt to each of `grade_check` and `pages_health`

#### Scenario: A line of a row that runs in the process of a sweep
- **WHEN** `devops roadmap sweep` runs the row `retitle`, which reports one result, and Loki holds the stderr of the sweep in the container `main` and the OpenTelemetry copy of the line
- **THEN** the report gives 1 attempt to `retitle`

#### Scenario: The dashboard reads the same lines
- **WHEN** a panel of the row `Roadmap Job Success` reads the result lines
- **THEN** its query starts with the base of the report, and so does each Loki recording rule for the result lines

### Requirement: One workflow label records each verdict of a bot pull request
The package SHALL declare the workflow labels `verdict/mergeable`, `verdict/fix-implementation`, `verdict/discard-plan`, `verdict/discard-implementation` and `verdict/issue-changed`. A plan pull request SHALL read `verdict/fix-implementation` and `verdict/discard-plan`, and a delivery pull request SHALL read `verdict/fix-implementation` and `verdict/discard-implementation`. Both kinds SHALL read `verdict/mergeable` and `verdict/issue-changed`.

#### Scenario: The verdict labels of each kind
- **WHEN** the verdict labels of a plan and of a delivery are read
- **THEN** the plan reads `verdict/mergeable`, `verdict/fix-implementation`, `verdict/discard-plan` and `verdict/issue-changed`, the delivery reads `verdict/mergeable`, `verdict/fix-implementation`, `verdict/discard-implementation` and `verdict/issue-changed`, and each label is a workflow label

### Requirement: eval grades reads the bot pull requests of the window with one search
`devops roadmap eval grades` SHALL read the pull requests of the bot of `service.github_app.slug` that changed in the window, with their label and rename events, head branch, state, draft flag, and creation time, in one GraphQL search per 100 pull requests (`--repo` scopes the search). When the verdict read raises `GitHubUnreadError`, `grade_report` SHALL record `verdict_error`, keep all Loki rows, and render `verdicts not read: <reason>`.

#### Scenario: The search of the window and the repository
- **WHEN** a person runs `devops roadmap eval grades --repo example/app` at 2026-11-09T12:00:00Z with the slug `example-bot`
- **THEN** the command sends one GraphQL search for `is:pr author:app/example-bot updated:>=2026-11-02T12:00:00Z repo:example/app`

#### Scenario: No slug
- **WHEN** `service.github_app.slug` is not set
- **THEN** the command sends no request to GitHub, and its text names `service.github_app.slug`

#### Scenario: GitHub verdict read fails while Loki succeeds
- **WHEN** Loki returns grade rows and the GitHub verdict read raises `GitHubUnreadError`
- **THEN** `devops roadmap eval grades` prints `verdicts not read: <reason>` and keeps the Loki grade rows

### Requirement: Each wait that refine sets is a success
The success set of refine (`SUCCESS_RESULTS[RoadmapJob.REFINE]`) SHALL hold each value of `NextStep` that is a wait: `ready`, `person`, `split`, `blocked`, `alternatives` and `edit`. It SHALL NOT hold `retry`, `failed` or `none`. A test SHALL fail when a value of `NextStep` other than `retry`, `failed` and `none` is not in the set.

#### Scenario: An item with no verdict of the alternatives row waits
- **WHEN** refine runs the first try on a public item that has no verdict of the alternatives row
- **THEN** refine makes no proposal, and the line holds `result=alternatives success=true first_pass=true`

#### Scenario: A try that the job failed
- **WHEN** a refine attempt sets the next step `retry`
- **THEN** the line holds `success=false first_pass=false`

#### Scenario: A new next step
- **WHEN** `NextStep` gets a new value and the success set of refine does not hold it
- **THEN** the test of the success set fails

### Requirement: The implement row scores each drafted attempt by the forge state of its delivery
The report SHALL score the `drafted` lines of `implement` that name one pull request (`pull`) once, by that pull request: with n lines, a merge or an open pull request out of draft SHALL give 1 success and n - 1 failures, a close with no merge n failures, and a draft n lines in `drafts_pending`. A line with no `pull` SHALL take the newest delivery of its item. The verdicts and the rows SHALL count only the pull requests opened in the window. With no bot a `drafted` line SHALL count as written.

#### Scenario: Four drafted attempts
- **WHEN** the window holds `drafted` lines with no `pull` of items 7, 8, 9 and 10 and a `stopped` line of item 11, and the deliveries of 7 to 10 merged, are ready, closed with no merge, and are a draft
- **THEN** the implement row has 4 attempts, 2 successes and 1 draft pending

#### Scenario: No bot
- **WHEN** `service.github_app.slug` is not set and the window holds those lines
- **THEN** the implement row has 5 attempts and 4 successes

#### Scenario: Two Jobs on one pull request
- **WHEN** the window holds two `drafted` lines of item 7 that name one pull request, and it merged
- **THEN** the lines count 1 success and 1 failure

#### Scenario: Two pull requests of one item
- **WHEN** item 8 has a `drafted` line of a pull request that closed and one of a pull request that merged
- **THEN** the lines count 1 failure and 1 success

#### Scenario: A merged pull request, then a new draft
- **WHEN** item 9 has a `drafted` line of a pull request that merged and one of a new draft
- **THEN** the lines count 1 success and 1 draft pending

#### Scenario: A pull request opened before the window
- **WHEN** the only bot pull request of a repository was opened before the window
- **THEN** the report gives that repository no row

### Requirement: A version row counts every attempt and gives its infrastructure share
The report SHALL give each version with 10 attempts or more the count of all its attempts, infrastructure cuts included, and the share of the attempts that an infrastructure cut ended, beside the measure of the attempts with no cut.

#### Scenario: A version with an infrastructure cut
- **WHEN** the result lines of one version hold 12 attempts, and 3 of them ended with an infrastructure cut
- **THEN** the version row gives 12 all attempts, 3 infrastructure cuts and the share 0.25, beside the measure of 9 attempts

### Requirement: Counts query label set
The `COUNTS` grade query SHALL include a `keep` stage before its window range whose labels equal its `sum by` labels (`roadmap_job, repo, version, success, infra`).

#### Scenario: Seven-day counts query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds the `COUNTS` query
- **THEN** the expression includes `| keep roadmap_job, repo, version, success, infra [7d]` before the range closing brace

### Requirement: Classes query label set
The `CLASSES` grade query SHALL include `success="false"` and `infra="false"` filters and a `keep` stage retaining its `sum by` labels plus `success` and `infra`.

#### Scenario: Seven-day classes query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds the `CLASSES` query
- **THEN** the expression keeps `success="false"` and `infra="false"` filters and ends the log pipeline with `| keep roadmap_job, repo, failure_class, success, infra`

### Requirement: Drafted query label set
The `DRAFTED` grade query SHALL keep `roadmap_job`, `result`, and `infra` filters and include a `keep` stage whose labels equal `repo, item, pull, first_pass`.

#### Scenario: Seven-day drafted query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds the `DRAFTED` query
- **THEN** the expression keeps the implement drafted and infra filters and includes `| keep repo, item, pull, first_pass [7d]`

### Requirement: First-passes query label set
The `FIRST_PASSES` grade query SHALL keep `success="true"`, `infra="false"`, and `first_pass="true"` filters and include a `keep` stage retaining `roadmap_job, repo, first_pass`.

#### Scenario: Seven-day first-passes query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds the `FIRST_PASSES` query
- **THEN** the expression keeps `success="true"`, `infra="false"`, and `first_pass="true"` filters and includes `| keep roadmap_job, repo, first_pass [7d]`

### Requirement: Efficiency query label set
Each efficiency grade query SHALL include a `keep` stage retaining `roadmap_job, repo` and its unwrapped count label before `| unwrap`.

#### Scenario: Seven-day efficiency query
- **WHEN** `plan_grade_queries(GradeWindow.D7)` builds each efficiency query
- **THEN** the pipeline includes `| keep roadmap_job, repo, <count> | unwrap <count>` before `[7d]`

### Requirement: Split on the series limit
A count grade query SHALL split its window in half down to a `1h` floor and sum the partial vectors when Loki returns HTTP 400 with `maximum number of series`.

#### Scenario: Counts query on a store over the series limit
- **WHEN** Loki answers the `[7d]` `COUNTS` query with HTTP 400 naming `maximum number of series` and answers both `[84h]` half-window queries
- **THEN** `grade_report` queries both `[84h]` halves at `end - 84h` and `end` and returns their summed counts

#### Scenario: The efficiency counts of the grade check over the series limit
- **WHEN** the `grade-check` step reads the success counts of its efficiency signal and Loki answers the `[7d]` query with HTTP 400 naming `maximum number of series`
- **THEN** the step reads both `[84h]` halves and divides the token and seconds sums by the summed counts

### Requirement: No split on another 400
The report SHALL NOT split a query when Loki returns HTTP 400 without `maximum number of series`.

#### Scenario: A query with a syntax error
- **WHEN** Loki answers HTTP 400 with `parse error`
- **THEN** `grade_report` sends one query and raises `ServiceRequestError` with status 400

### Requirement: Grades command stops before the request when no Loki URL is set
`devops roadmap eval grades` MUST stop before a Loki request with an error that names `loki.url` when no `--loki-url` or `loki.url` setting is configured.

#### Scenario: Grades with no URL
- **WHEN** `loki.url` is unset and `devops roadmap eval grades --window 24h` runs with no `--loki-url` and a fake HTTP client that records each request
- **THEN** the command exits non-zero, its output contains `loki.url`, and the fake records no request

### Requirement: Body hash on judge verdict
The `refine_judge` result line SHALL record the `body_hash` of the proposal that the judge reviewed.

#### Scenario: Judge result line holds body hash
- **WHEN** a test builds the `refine_judge` result line for a proposal body
- **THEN** the result line holds `body_hash` equal to the SHA-256 of the proposal body

### Requirement: Outcome resolution from records
The job grade report SHALL resolve each `refine_judge` verdict in the window to `held`, `not_held`, or `open` from later roadmap records of its item, with no model call.

#### Scenario: Verdict with no later record
- **WHEN** a `refine_judge` verdict for item 5905 has no later roadmap record of item 5905
- **THEN** the report marks the verdict `open`

#### Scenario: Resolver runs with no model
- **WHEN** a test runs the outcome resolver on a fixed result-line set
- **THEN** the resolver makes no model call and returns the fixed outcomes

### Requirement: Approval held or not held by records
The report SHALL mark an approved verdict `held` when a later `status/planned` label event follows it first, and `not_held` when a later `status/new` label event or different-body refusal precedes `status/planned`.

#### Scenario: Planned label after approval
- **WHEN** an approved verdict for item 5905 precedes a `status/planned` label event of item 5905
- **THEN** the report marks the approved verdict `held`

#### Scenario: Return after approval
- **WHEN** an approved verdict for item 5905 with body hash H precedes a `status/new` label event of item 5905 and no `status/planned` event
- **THEN** the report marks the approved verdict `not_held`

### Requirement: Refusal held or not held by records
The report SHALL mark a refused verdict `held` when a later `status/new` label event or different-body approval follows it, and `not_held` when a later approval reviews the same body hash.

#### Scenario: Person returns the item
- **WHEN** a refused verdict for item 5905 precedes a `status/new` label event of item 5905
- **THEN** the report marks the refused verdict `held`

#### Scenario: Later changed proposal is approved
- **WHEN** a refused verdict for item 5905 with body hash H precedes an approved verdict for item 5905 with body hash H2
- **THEN** the report marks the first refused verdict `held`

#### Scenario: Same proposal is approved later
- **WHEN** a refused verdict for item 5905 with body hash H precedes an approved verdict for item 5905 with body hash H
- **THEN** the report marks the refused verdict `not_held`

### Requirement: Judge success ratio and counts
The report SHALL count held verdicts over closed verdicts (`held + not_held`), exclude open verdicts from the ratio while keeping attempts, and show `approved=` and `refused=` counts beside `refine_judge`.

#### Scenario: Held and open verdicts set the ratio
- **WHEN** the window holds one held verdict, one `not_held` verdict, and two open verdicts
- **THEN** the `refine_judge` success ratio is `0.5`

#### Scenario: Counts in the report
- **WHEN** the window holds three approved and two refused verdicts
- **THEN** the report shows `approved=3` and `refused=2`

### Requirement: Tokens recorded on refine, alternatives, and refine_judge result lines
The `refine`, `alternatives`, and `refine_judge` jobs SHALL open `attempt_context()` around each attempt so each logged result line carries `tokens=`, with nested `refine_judge` tokens isolated from `refine`, producing non-null efficiency values in `devops roadmap eval grades`.

#### Scenario: Each job logs fake model call tokens separately
- **WHEN** `refine`, `alternatives`, or `refine_judge` executes an attempt with a fake model call reporting `tokens`
- **THEN** each job's result line contains its own `tokens=` count, `refine` excludes `refine_judge` tokens, and `grade_report` computes non-null efficiency

### Requirement: Model name on the result line
The result line SHALL write the served model name in `model=` and the gateway route name in `route=` when they hold `:` or `/`, up to 128 characters without spaces or `=`.

#### Scenario: A served model name with a colon
- **WHEN** an attempt records the served model `qwen3.8:27b` on the gateway route `local/qwen3.8:27b`
- **THEN** the line holds `model=qwen3.8:27b` and `route=local/qwen3.8:27b`, not `model=other`

### Requirement: Model and input-token counts of an attempt
The attempt context SHALL record the input tokens of each model request and the number of different served models that answered, and the implement runner SHALL report each model request rather than one total for the Job.

#### Scenario: Three requests from two models
- **WHEN** an implement attempt makes three model requests with 1,000, 3,000 and 8,000 input tokens from two models
- **THEN** the result line holds `models=2`, `input_tokens_p50=3000` and `input_tokens_max=8000`

### Requirement: The per-model grade row
`devops roadmap eval grades --by-model` SHALL give one row for each workflow, model, and route with the attempt count `n`, the success ratio `p`, the Wilson 95% interval, and the first-pass ratio.

#### Scenario: A report with two models
- **WHEN** `devops roadmap eval grades --by-model` reads lines of one workflow that name two models
- **THEN** the report holds one row for each model with its count, ratio, interval and first-pass ratio

### Requirement: The token and cost columns of a row
Each per-model row SHALL give the median and p90 of `input_tokens_max`, and the seconds and cost of each success.

#### Scenario: A row with five attempts
- **WHEN** a workflow and model has five attempts with input-token maxima of 2,000, 2,000, 4,000, 6,000 and 8,000
- **THEN** the row holds a median of 4,000, a p90 of 8,000, and the seconds and cost of each success

### Requirement: The hosted flag and the context window
Each per-model row SHALL take its `hosted` flag from the route name and its `context_window` from `ai.for_task(task).context_window`.

#### Scenario: A local route with a task window
- **WHEN** a line holds `route=local/qwen3.8:27b` and the task of the workflow sets `context_window` 32768
- **THEN** the row is local and its window is 32768 tokens

### Requirement: The local candidate rule
A per-model row SHALL be recommended as `local candidate` when the grade is `90` or `100`, `n >= 30`, the route is hosted, and the p90 of `input_tokens_max` is at most half of the workflow task `context_window`.

#### Scenario: Intake at grade 100 with a 32K task window
- **WHEN** 37 intake attempts are all first pass at 3,200 input tokens, the route is hosted, and the task sets `context_window` 32768
- **THEN** the row is a local candidate with `n=37`, the Wilson interval and the 32768-token window

### Requirement: The frontier candidate rule
A per-model row SHALL be recommended as `frontier candidate` when the grade is under `80`, `n >= 30`, and half or more of its failures with `infra=false` belong to capability classes (`plan_defect`, `test`, `lint`, `types`, `no_change_in_fix`, `tests_lost`, `outside_plan`, `parser`).

#### Scenario: Stage failures from the plan
- **WHEN** 40 stage attempts at 0.55 have 70% `plan_defect` failures and 30% `ci_infra` failures
- **THEN** the row is a frontier candidate

### Requirement: No frontier candidate from the infrastructure
A per-model row MUST NOT be recommended as a frontier candidate when fewer than half of its failures with `infra=false` belong to capability classes.

#### Scenario: Stage failures from the infrastructure
- **WHEN** 40 stage attempts at 0.55 have 70% `ci_infra` failures
- **THEN** the row has no recommendation

### Requirement: The recommendation in the JSON output
The report SHALL write each recommendation and its evidence (`attempts`, Wilson interval `lower`/`upper`, `top_classes`, `context_window`) in its `--format json` output.

#### Scenario: The JSON output
- **WHEN** `devops roadmap eval grades --by-model --format json` runs
- **THEN** each row holds its recommendation with `n`, the Wilson interval, the top classes and the context size

### Requirement: The owner hold on Sonnet
The report SHALL show `frontier candidate, held by the owner` when a frontier candidate names `claude-sonnet-5-5` as its model or route, and start no trial.

#### Scenario: A frontier candidate on a held model
- **WHEN** a frontier candidate names the route or model `claude-sonnet-5-5`
- **THEN** the report shows `frontier candidate, held by the owner` and starts no trial

### Requirement: The first verdict label scores a bot pull request by its kind
A bot pull request whose title at its first verdict label event starts with `docs(spec): plan #` or `docs(openspec): plan #` SHALL score stage; others SHALL score implement. The search SHALL read `LABELED_EVENT` and `RENAMED_TITLE_EVENT` (`previousTitle`) with `pageInfo.hasNextPage` in one `timelineItems` call and raise `GitHubUnreadError` on overflow. Unlabeled PRs SHALL use the current title, and cross-kind first labels SHALL stay unscored.

#### Scenario: A plan that needs a fix and then can merge
- **WHEN** the label events of a plan pull request are `type/docs`, `verdict/fix-implementation` and `verdict/mergeable`, in this order, and the step `fix-checks` removed `verdict/fix-implementation`
- **THEN** the verdict of the plan is needs fix

#### Scenario: The old label
- **WHEN** the label events of a plan pull request are `plan/needs-fix` and `verdict/mergeable`
- **THEN** the verdict of the plan is mergeable

#### Scenario: Plan verdict before rename
- **WHEN** a bot pull request opens with a plan title, gets `verdict/mergeable`, and later renames to a delivery title
- **THEN** `read_bot_pulls` returns `PullKind.PLAN` with `Verdict.MERGEABLE` and counts it for stage

#### Scenario: Delivery verdict after rename
- **WHEN** a bot pull request opens with a plan title, renames to a delivery title, and gets `verdict/fix-implementation`
- **THEN** `read_bot_pulls` returns `PullKind.DELIVERY` with `Verdict.NEEDS_FIX` and counts it for implement

#### Scenario: More than one page of timeline events
- **WHEN** GitHub returns `timelineItems.pageInfo.hasNextPage` as true on a pull request
- **THEN** `read_bot_pulls` raises `GitHubUnreadError` naming the pull request number and timeline page limit

### Requirement: The report gives the verdict score and the attempt ratio
For the stage and implement rows the report SHALL give the pull requests, the open and the unscored ones, the count and the share of each verdict over the pull requests with a verdict, the attempt ratio `p`, and the verdict score `(mergeable + w × needs fix) / (mergeable + needs fix + discards)`, where `w` is `roadmap.verdict_partial_score` (default 0.5). Issue changed SHALL stay out of the score.

#### Scenario: The score of stage
- **WHEN** the plan pull requests of the window have the first verdicts mergeable, mergeable, needs fix, discard plan and issue changed, and one plan has no verdict
- **THEN** the stage row gives 6 pull requests, 1 open, the share 0.4 of mergeable, and the score 0.625

#### Scenario: The partial score setting
- **WHEN** `roadmap.verdict_partial_score` is 1 and the plan pull requests have the first verdicts mergeable and needs fix
- **THEN** the stage score is 1.0

### Requirement: The effort on the stage and implement result line
Each `stage` and `implement` result line SHALL carry `effort=` with `low`, `medium`, `high` or `none` immediately after `first_pass=`, taken from the item's `effort/*` label at the attempt.

#### Scenario: A low-effort item and an item with no effort label
- **WHEN** a `stage` or `implement` attempt of an item that holds `effort/low` and an attempt of an item with no `effort/*` label log their result lines
- **THEN** the lines hold `effort=low` and `effort=none` immediately after `first_pass=`

### Requirement: The effort split of the report
With `--by effort`, `devops roadmap eval grades` SHALL group the attempts of each workflow and repository by the `effort=` field of its result lines, count a line with no `effort=` field as `none`, and add an `efforts` list to each workflow row of the JSON report.

#### Scenario: A line from before the field
- **WHEN** the effort query answers with one stage line that holds `effort=high` and one stage line of the same job and repository with no `effort=` field
- **THEN** the report gives 1 `high` attempt and 1 `none` attempt, and the JSON row holds both in its `efforts` list

### Requirement: Attempts, successes and the Wilson interval for each effort
The `--by effort` report SHALL give, for each workflow, repository and effort with a line, the attempts with `infra=false`, the successes, `p` and the Wilson 95% interval of `p`.

#### Scenario: 4 successes in 5 low-effort attempts
- **WHEN** the report splits a stage row of 4 successes in 5 `low` attempts and 1 success in 2 `high` attempts
- **THEN** the `low` row gives 5 attempts, 4 successes, a `p` of 0.8 and a Wilson 95% interval that holds 0.8, and the `high` row gives 2 attempts and 1 success

### Requirement: The flag adds the effort query and the table
`devops roadmap eval grades` SHALL add the effort query to its plan and print the effort table only when `--by effort` is set.

#### Scenario: The dry run with and without the flag
- **WHEN** a person runs `devops roadmap eval grades --dry-run` and `devops roadmap eval grades --by effort --dry-run`
- **THEN** the second plan holds one more query that groups the counts by `effort`, and the first plan holds no effort query and prints no effort table

### Requirement: The split changes no job grade
The `--by effort` split SHALL NOT change the grade, the attempts or the ratio of the workflow row.

#### Scenario: A graded row split by effort
- **WHEN** the report splits a row of 30 attempts with 24 successes by effort
- **THEN** the row keeps its grade, 30 attempts and a `p` of 0.8, and each effort row carries its own attempts and successes

### Requirement: Baseline success ratio and cold start gate
The `roadmap-job-grades` monitoring group SHALL record the 28-day non-infrastructure attempts, successes, and success ratio `p̄` for each workflow and repository, and record baseline readiness `1` only when at least 100 attempts exist across at least 28 days of lines.

#### Scenario: 28-day ratio and cold start gate from a fixture
- **WHEN** `promtool test rules` runs a fixture with 28 days and 100 or more attempts for one workflow and repository, plus a cold-start fixture under 28 days or under 100 attempts
- **THEN** the command exits 0, the 28-day success ratio equals the expected proportion, readiness is `1` for the full baseline, and readiness is `0` on cold start

### Requirement: Binomial lower limit
The `roadmap-job-grades` monitoring group SHALL record the binomial lower limit `p̄ − 3·√(p̄(1 − p̄)/n)` for the 7-day attempt count `n` when the baseline is ready, and record whether the 7-day ratio sits below that limit.

#### Scenario: Lower limit at p̄ 0.95 and n 40
- **WHEN** `promtool test rules` runs a fixture with a ready 28-day `p̄` of 0.95 and a 7-day `n` of 40
- **THEN** the command exits 0 and the recorded lower limit is 0.85 within 0.01 of the formula result

### Requirement: Efficiency targets and signal
The `roadmap-job-grades` monitoring group SHALL record the 28-day median and p90 of tokens, seconds, and cost per success alongside each 7-day median, and record each efficiency signal as `1` when the baseline is ready and the 7-day median exceeds the 28-day p90.

#### Scenario: 7-day median over 28-day p90
- **WHEN** `promtool test rules` runs a fixture whose 7-day median tokens exceed its 28-day p90 tokens with a ready baseline
- **THEN** the command exits 0 and the recorded token efficiency signal is `1`

### Requirement: Under its own normal and efficiency signals in the grade report
The grade report SHALL show `under its own normal` when the recorded baseline is ready and the 7-day ratio is below the recorded lower limit, SHALL show the `efficiency` signal when the baseline is ready and a 7-day median exceeds its 28-day p90, and SHALL keep the owner floor grade unchanged.

#### Scenario: 0.82 on a 0.95 baseline and elevated token median
- **WHEN** a test builds the grade report with a ready 28-day `p̄` of 0.95, 7-day `n` of 40, 7-day `p` of 0.82, 28-day p90 tokens of 1000, and 7-day median tokens of 1200
- **THEN** the report includes `under its own normal` and `efficiency` (`tokens`) signals while the owner floor grade stays unchanged

### Requirement: Cold start fallback
While the recorded baseline is absent or not ready (under 28 days of lines or under 100 attempts), the grade report and `grade-check` SHALL emit no `under its own normal` signal. While the baseline is not ready, they SHALL show the `efficiency` signal when a recorded 7-day median is 25% or more above its recorded 28-day median, and SHALL NOT compare a mean with a median.

#### Scenario: Cold start uses fixed 25% threshold
- **WHEN** a test builds the grade report for a workflow not yet at baseline readiness (`ready=false`) with a 7-day median 25% above the 28-day median
- **THEN** no `under its own normal` signal is shown and the report shows the `efficiency` signal

#### Scenario: A few large attempts raise the mean
- **WHEN** the baseline is not ready, the 7-day mean is 10 times the 28-day median, and the 7-day median equals the 28-day median
- **THEN** the report shows no `efficiency` signal

### Requirement: Grade-check reads recorded signals from Prometheus
`devops roadmap step grade-check` SHALL read the recorded lower limit and efficiency signals from Prometheus and MUST NOT run its own 4-week Loki baseline queries.

#### Scenario: Grade-check reads recorded limit and efficiency
- **WHEN** `grade-check` runs with a configured Prometheus URL returning recorded lower limit and efficiency series
- **THEN** the step reports the `under its own normal` and efficiency signals from Prometheus and sends no 4-week Loki baseline queries

### Requirement: Per-engine eval grades
`devops roadmap eval grades` SHALL compute and render per-engine grade rows holding the grade, success ratio, plans that build, first passes, tokens per success, and seconds per success for each engine with stage result lines.

#### Scenario: Two engine rows
- **WHEN** `LokiFake` serves stage result lines for both `coder` and `kilo` engines and the grade report runs
- **THEN** the report contains one `EngineGrade` row per engine and renders their grades, success ratios, plans that build, first passes, tokens per success, and seconds per success

### Requirement: The grade report counts each refine failed check
For `refine` attempts with `success=false` and `infra=false`, the report SHALL count each `failed_1` value with no cap and render a second `Failed checks:` list beside `Failure classes:`, keeping `top_classes` (including `none`) and `_FIELDS` unchanged.

#### Scenario: Refine failures with class none and form_check
- **WHEN** Loki holds `refine` failure lines (`infra=false`) with `class=none failed_1=missing_source` and `class=form_check failed_1=acceptance_criteria.0.then`
- **THEN** the `refine` row reports `top_classes` containing both `none` and `form_check`, reports `failed_checks` with both `missing_source` and `acceptance_criteria.0.then`, and `render_grade_report` shows `Failed checks:`

### Requirement: Dashboard and documentation show refine failed checks
The dashboard row `Roadmap Job Success` in `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL display `failed_1` counts in a panel starting with `RESULT_LINES`, and `docs/roadmap/job-success.md` SHALL document both the report list and the dashboard panel.

#### Scenario: Dashboard panel query uses RESULT_LINES
- **WHEN** inspecting panel `Refine: failed checks (7 d)` in `k8s/devops/dashboards/roadmap-service-telemetry.json`
- **THEN** its query starts with `RESULT_LINES` and groups by `failed_1`

### Requirement: Release compare version window and paged result-line read
`version_compare` SHALL split attempts into an after window from the first result line of version `V` to `now` (capped at 7 days) and a before window covering the 7 days before `V`'s first merge, excluding the gap between merge and first line, and the result-line reader SHALL read all pages from Loki `/loki/api/v1/query_range` through `read_loki_window`, so that an entry whose timestamp is the oldest timestamp of a page is returned.

#### Scenario: Window bounds exclude gap and out-of-window lines
- **WHEN** a fixture places result lines inside the after window, inside the before window, in the gap between merge and first result line, and outside both windows
- **THEN** the compare window helper returns only the attempts inside the before and after windows

#### Scenario: Paged reader collects all pages
- **WHEN** a fake Loki endpoint returns two pages of result lines
- **THEN** the reader returns the result lines from both pages

#### Scenario: An entry at the oldest timestamp of the first page
- **WHEN** the fake Loki returns only the entries with `start` not later than the timestamp and the timestamp below `end`, a full first page, and a second page that holds one more entry with the oldest timestamp of the first page
- **THEN** `read_result_lines` returns that entry

### Requirement: Release compare statistical signals and multiple-comparison control
The version compare SHALL run `statsmodels.stats.proportion.test_proportions_2indep(..., method="score")` (minimum `MIN_ATTEMPTS` per side, `p < 0.05`, ratio fell) for success, SHALL run `scipy.stats.mannwhitneyu` on successful attempts' tokens and seconds (minimum 10 successes per side, `p < 0.05`, median rose) plus failure-loaded per-success cost, and SHALL apply Benjamini-Hochberg FDR control across comparisons before emitting a verdict.

#### Scenario: Success ratio drop signals only when significant
- **WHEN** 40 attempts at 0.90 before are compared with 30 attempts at 0.60 after, and separately with 30 attempts at 0.85 after
- **THEN** a success regression signal is emitted for 0.60 and none is emitted for 0.85

#### Scenario: Doubled success medians or doubled failed-attempt cost signals efficiency change
- **WHEN** one fixture doubles successful median tokens from 1.0M to 2.0M (`n >= 10` per side), and another doubles failed-attempt cost while keeping equal success medians
- **THEN** both fixtures return an efficiency signal

#### Scenario: Benjamini-Hochberg suppresses 1 of 20 at p=0.04
- **WHEN** 1 comparison has `p = 0.04` and 19 comparisons have `p = 0.90`
- **THEN** Benjamini-Hochberg adjustment suppresses any verdict

### Requirement: Aggregate `--since-version` grade and minimum attempt guard
`devops roadmap eval grades --since-version <V>` SHALL print `too few` with no p-value when attempts fall below `MIN_ATTEMPTS`, and SHALL report one aggregate grade across version `V` and later versions from the first line of `V` to `now` (capped at 7 days).

#### Scenario: Below minimum prints too few without p-value
- **WHEN** a fixture has 25 before attempts and 15 after attempts
- **THEN** `--since-version` output contains `too few` and no p-value

#### Scenario: Aggregate grade across V and later versions
- **WHEN** 30 attempts occur from the first line of `V` across `V` and three newer versions each under 10 attempts
- **THEN** `--since-version V` reports 30 attempts and one aggregate grade

### Requirement: Shared `devops-signal` comment link format
`signal_link` SHALL parse and format `<!-- devops-signal {...} -->` HTML comment blocks with at most 20 lines and widened key fields where optional `value` is a number or boolean only, raising `SignallinkError` in strict mode and recording refused lines via `scan_signal_links`, while reading `devops-job-grade` markers as `kind="job_grade"`.

#### Scenario: Signal link round-trip, job-grade mapping, and strict validation
- **WHEN** valid links round-trip through format and parse, a `devops-job-grade` marker is parsed, and inputs with a string `value`, unknown field, or 21 lines are parsed
- **THEN** valid links round-trip identically, the marker yields `kind="job_grade"`, and invalid inputs raise `SignallinkError`

#### Scenario: Key fields without value parse cleanly and invalid lines do not hide sibling links
- **WHEN** a Markdown body contains `usage_error`, `config`, `job_grade`, `job_efficiency`, or `tool_error` links without `value`, alongside one invalid `devops-signal` block
- **THEN** `scan_signal_links` returns every valid link and records the invalid block with its line number and raw text

### Requirement: Intervention effect estimators and guard checks
`effect` SHALL evaluate before/after outcomes across item units, returning `too few` under `MIN_ATTEMPTS`, `check the measure` at 30/30 after successes, `worse` for significant drops (0.90 to 0.60 across 40 units), `held` or `not shown` for guard margins, `fell` for control-adjusted target drops (60 to 6), and `not shown` when one hour holds more than 25% of bad events.

#### Scenario: Effect verdicts cover drops, guards, controls, and hourly clusters
- **WHEN** tested across each effect fixture (too few, 30/30 all-success, 0.90->0.60 drop, guard margins, 60->6 target drop with flat control, and >25% hourly outlier)
- **THEN** each fixture returns its exact expected verdict

### Requirement: SciPy dependency and `roadmap-pipeline` Deploy annotations
`pyproject.toml` SHALL declare `scipy` directly alongside `statsmodels`, and `k8s/devops/dashboards/roadmap-pipeline.json` SHALL include the `Deploys` annotation query scoped to the `devops` Argo CD application.

#### Scenario: Direct SciPy dependency and dashboard lint pass
- **WHEN** `uv tree --depth 1` and Grafana dashboard linting run
- **THEN** `scipy` appears as a direct dependency and `roadmap-pipeline.json` lints cleanly with its `Deploys` annotation query

### Requirement: Per-engine infrastructure share column
The per-engine grade table SHALL show the infrastructure share of each engine in a column labeled by `grades_column_infra`.

#### Scenario: Kilo infrastructure share
- **WHEN** a `LokiFake` serves stage result lines of the `coder` and `kilo` engines to `render_grade_report` in `tests/roadmap/test_job_grade_report.py`, and 2 of the 10 `kilo` lines have `infra=true`
- **THEN** the rendered per-engine table shows `0.20` in the `Infra` column of the `kilo` row

### Requirement: Stage engine share manifest
`k8s/devops/configmap.yaml` SHALL set `roadmap.stage.engine_share` to `50` under `roadmap.stage` and SHALL NOT set `roadmap.stage.engine` to `kilo`.

#### Scenario: ConfigMap manifest validation
- **WHEN** `uv run pre-commit run --files k8s/devops/configmap.yaml` runs
- **THEN** the command exits 0 and every hook passes

### Requirement: Persistent per-item attempt counter across unit checkouts and row retries
The roadmap checkout store SHALL persist `<job>.attempts` for `refine`, `alternatives`, `stage`, `implement`, and `intake`, increment it on each checkout, reset it to `"0"` on a success result, and emit `attempt` on checked-out result lines while omitting `attempt` for person-started runs. The result `changed` SHALL take the increment of its checkout back.

#### Scenario: Checkout increments attempts and success resets the counter
- **WHEN** a roadmap job checks out an item twice and completes with a success result on the second checkout
- **THEN** `<job>.attempts` records `"1"` then `"2"`, resets to `"0"` on check-in, and logs `attempt=2` on the result line

#### Scenario: A write that the store refuses is no attempt
- **WHEN** `<job>.attempts` is `"2"`, a unit checks the item out, and the store refuses its end write because the item changed
- **THEN** `<job>.attempts` records `"3"` and then `"2"`, and the unit logs no result line

#### Scenario: Row retries emit dedicated first-pass attempt fields
- **WHEN** `fix_checks` or `fix_conflict` logs a reported job result
- **THEN** the log record carries `attempt` and `fix_checks_attempt` or `fix_conflict_attempt`, and `FIRST_PASS` grades against the row-specific attempt field

### Requirement: A watch-row stop of a plan counts one stage attempt
For each `stage` `stopped` line with `row=watch` and `pull` that names a plan pull request, the grade report SHALL take one `staged` line of the same repository, item and `plan` out of the window attempts, successes and first passes, capped by the staged lines of that plan. The stop line SHALL count as written. Version rows, trend windows, the dashboard and the plan outcome count lines as written.

#### Scenario: One staged line and the stop of the same plan
- **WHEN** the window holds one `job=stage` `result=staged` line with `plan` 30 and `first_pass=true` and one `job=stage` `result=stopped` line with `row=watch`, `pull` 30 and class `no_change_in_fix` for the same item
- **THEN** the `stage` row has 1 attempt, 0 successes and 0 first passes, and `no_change_in_fix` is a failure class of the row

#### Scenario: A stop with no staged line
- **WHEN** the window holds a `stage` watch-row stop line for a plan with no `staged` line of the same repository, item and `plan`
- **THEN** the `stage` row counts the stop line as written

#### Scenario: A staged line with no stop
- **WHEN** the window holds one `stage` `staged` line and no watch-row stop of its plan
- **THEN** the `stage` row counts one attempt and one success

### Requirement: The split of refine by the number of proposal runs
With `--by branch_runs`, `devops roadmap eval grades` SHALL give, for each value of `branch_runs` in the result lines of refine, the attempts with `infra=false`, the successes, `p`, the Wilson 95% interval and the cost for each success. A refine line with no `branch_runs` SHALL count as a line of 1 run. The split SHALL NOT change the row of the workflow.

#### Scenario: Lines of 1 and of 2 runs
- **WHEN** the queries answer with refine lines of 2 runs, of 1 run and with no `branch_runs`
- **THEN** the report gives one row for 1 run, which includes the lines with no field, and one row for 2 runs, each with its interval and its cost
