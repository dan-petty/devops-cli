# roadmap-pr-review Specification

## Purpose
The step `devops roadmap step review` gives each open bot pull request one verdict of the review gate (mergeable, needs fix, discard plan, discard implementation, issue changed), records it as a verdict label that the grades read, and takes the next action of the verdict, so a bot pull request does not wait for a person to find out what it needs.

## Requirements

### Requirement: The model decides only what the facts leave open
When no rule applies, the step SHALL ask two reviewers. The first (`ai.tasks.review`) says whether the diff does what the plan and the issue ask. The second (`ai.tasks.review_defects`) says whether the diff adds a defect. The step SHALL keep only evidence that names a file of the diff, and a discard with no such evidence SHALL become needs fix. A confirm run decides needs fix. A request over `roadmap.review.token_budget` SHALL send nothing and fail with the class `limit_reached`.

#### Scenario: A discard with no evidence becomes needs fix
- **WHEN** a reviewer of a delivery answers discard and names no file of the diff
- **THEN** the verdict of that reviewer is needs fix

#### Scenario: A request over the cap sends nothing
- **WHEN** the request of the review is over `roadmap.review.token_budget`
- **THEN** the judge raises an error that names the setting and sends no model request

### Requirement: The step writes one verdict and its next action
With `--confirm` in mode `on`, the step SHALL read the head and labels again, post its COMMENT reviews, set its verdict label, and record the verdict before it changes the draft state. It SHALL keep another verdict label set after its first read, and then only review and record. Mergeable SHALL mark a draft ready with the judged head; needs fix and issue changed SHALL make a draft again of a pull request that a bot marked ready. A discard of the model alone SHALL only label and review.

#### Scenario: Mergeable marks the draft ready
- **WHEN** the verdict of a draft delivery is mergeable
- **THEN** the step labels it `verdict/mergeable`, removes its other own verdict labels, posts its COMMENT reviews, marks it ready, records `stage.ready` for a plan, and counts no failed round

#### Scenario: A ready pull request that needs a fix becomes a draft
- **WHEN** the verdict of a pull request that a bot marked ready for review is needs fix or issue changed
- **THEN** the step makes it a draft again with the judged head

#### Scenario: A discarded delivery returns its item
- **WHEN** the verdict of a delivery is a discard implementation of a rule
- **THEN** the step deletes its branch with a lease on the judged head, then closes the pull request, and the item is New with no `implement.pr`

#### Scenario: A moved head writes nothing
- **WHEN** the head moves between the read and the first write
- **THEN** the step returns `skipped` and writes no review, no label and no mark

#### Scenario: A discard of the model alone closes nothing
- **WHEN** the model alone gives a discard
- **THEN** the step labels the pull request and reviews that an agent decides the discard and a second agent checks the choice, and closes nothing, deletes no branch and needs no withdraw

#### Scenario: The ready mark of a person stays
- **WHEN** a person marked the pull request ready and the verdict is needs fix
- **THEN** the pull request stays ready, and the action says that a person marked it ready

#### Scenario: Another verdict label set during the run
- **WHEN** the phase `prepare` reads `verdict/mergeable` on a delivery draft, a person replaces it with `verdict/fix-implementation`, and the reviews give mergeable
- **THEN** the phase `publish` posts its reviews and records the verdict, the pull request keeps `verdict/fix-implementation` and stays a draft, and the report names that label

#### Scenario: Another verdict label set during a run that discards
- **WHEN** a person sets `verdict/fix-implementation` after the phase `prepare`, and a rule gives a discard
- **THEN** the phase `publish` deletes no branch, closes no pull request, returns no item, and the label stays

#### Scenario: No verdict label set during the run
- **WHEN** the verdict label is the same in both reads, or it was taken off, and the reviews give mergeable
- **THEN** the pull request holds only `verdict/mergeable`, and the step marks the draft ready

### Requirement: The grades read the verdict that the step writes
Each label that the step writes SHALL read back as its verdict in `devops roadmap eval grades`. Each judged or failed attempt SHALL log one result line of the job `review`.

#### Scenario: A label of the step scores in the grades
- **WHEN** the step labels a delivery `verdict/fix-implementation`
- **THEN** the grades read the label event as needs fix and score it with the partial score

### Requirement: The watch row holds the ready mark of work that a verdict sent back
The watch row SHALL NOT mark ready a green bot pull request that holds a verdict label other than `verdict/mergeable`.

#### Scenario: A plan with Issue changed stays a draft
- **WHEN** a green plan draft of the bot holds `verdict/issue-changed`
- **THEN** the watch row does not mark it ready and records no `stage.ready`

#### Scenario: Mergeable does not hold the ready mark
- **WHEN** a green bot pull request holds only `verdict/mergeable`
- **THEN** the ready step is due

### Requirement: One Issue changed verdict answers one issue text
After an Issue changed verdict for an issue text, the same text SHALL give no second Issue changed verdict, so the updated work for that text gets its own verdict.

#### Scenario: The updated work of an edited issue is judged
- **WHEN** a new head comes for an issue text that an Issue changed verdict answered
- **THEN** the rules and the model judge the new head

### Requirement: A discard of a rule writes its verdict on the issue
A discard of a rule SHALL write the verdict, its reason and its evidence in the return comment on the issue, which the jobs and refine read. After that comment, the step SHALL post a comment on the pull request with the line "The review discarded this pull request. The verdict is on #<issue>: <url>." and the page of the return comment. A call that ends a discard on the closed pull request SHALL post no comment.

#### Scenario: A discarded delivery
- **WHEN** the verdict of a delivery is a discard implementation of a rule with a reason and one line of evidence
- **THEN** the return comment on the issue holds the reason and the evidence, and the comment of the step on the pull request holds the page of that comment and not the reason

### Requirement: The step guards its reviews and gives the cap to an agent
The step SHALL send no request in the mode `off`, and SHALL write nothing without `--confirm` or in `plan`. It SHALL skip a head that moved from `--head`, and an item that a live runner or stage Job holds. It SHALL stop on a pull request of a person or a claim label other than `owner/service`. It SHALL run the rules on each call and ask each reviewer once for a head and issue text. It SHALL judge a new head also when `roadmap.review.rounds` failed rounds are spent.

#### Scenario: The mode off sends no request
- **WHEN** `roadmap.review.mode` is `off`
- **THEN** the step returns `skipped` and sends no request

#### Scenario: Without confirm the step plans
- **WHEN** the step runs without `--confirm`
- **THEN** it returns the verdict and the action that it would take, and writes nothing

#### Scenario: A live runner Job skips the review
- **WHEN** the record of the item names an implement Job with no recorded state
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: A new head gets a verdict when no fix round is left
- **WHEN** the pull request has 3 failed rounds and a new head
- **THEN** the step asks each reviewer about the new head and writes the verdict

#### Scenario: A live stage Job skips the review
- **WHEN** the record of the item names a stage Job (`stage.job`)
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: The claim of the Service does not stop the review
- **WHEN** the item and the pull request hold `owner/service`
- **THEN** the step judges the pull request

#### Scenario: A new fact on a judged head gives a new verdict
- **WHEN** a plan that has the verdict mergeable on its head gets the label `verdict/fix-implementation`
- **THEN** the step gives needs fix with `fix-checks` and asks no model again

### Requirement: A discard of a rule follows an order that a later call repairs
A discard of a rule SHALL check the shared branch and the withdraw before the first write, then record its start, delete the branch with a lease on the judged head, close the pull request, and return the item. A call on the closed pull request with that record SHALL end the discard. A branch that holds the work of the plan and of its delivery SHALL be left for an agent, whose choice a second agent checks.

#### Scenario: A failed delete closes nothing
- **WHEN** the delete of the branch fails
- **THEN** the pull request stays open and the item keeps its keys, so the next call tries again

#### Scenario: A call on the closed pull request ends the discard
- **WHEN** the pull request closed after the delete and the item still records it with the start of the discard
- **THEN** the step deletes the branch if it is there and returns the item to New

#### Scenario: No withdraw writes nothing
- **WHEN** a discard of a rule has no withdraw
- **THEN** the step raises before it comments or labels

#### Scenario: A shared branch is left for an agent
- **WHEN** `implement.branch` of a plan, or `stage.pr` of a delivery, names the branch of the pull request
- **THEN** the step comments that an agent decides the discard and a second agent checks the choice, and deletes and closes nothing

### Requirement: A wait on CI infrastructure ends in one agent run of the check
Each wait on a head whose only failed checks are of CI infrastructure SHALL log one line. With writes, the step SHALL record the time of the first wait of the head, and after `roadmap.review.infra_wait_hours` it SHALL comment once that an agent runs the failed check again 1 time and comments the evidence when it fails again, and give no verdict.

#### Scenario: A long wait on CI infrastructure goes to an agent
- **WHEN** the same head waited on CI infrastructure for `roadmap.review.infra_wait_hours`
- **THEN** the step returns `stopped` with one comment that gives 1 run of the failed check to an agent

### Requirement: The review is a COMMENT review of the judged head and never approves
The step SHALL post a verdict of a rule as one pull request review, and a verdict of the reviewers as one review for each reviewer. Each review SHALL have the event `COMMENT` and the judged head as its commit. The step SHALL send no review with the event `APPROVE` or `REQUEST_CHANGES`, and SHALL post no second review of a rule or of one reviewer for a head and issue text that a review of the session login already names.

#### Scenario: A failed check posts a COMMENT review and no approval
- **WHEN** a check failed on the head of a delivery and the step writes the verdict
- **THEN** the step sends one `POST` to the reviews of the pull request with the event `COMMENT` and the judged head, and sends no request with the event `APPROVE`

#### Scenario: A repeated head posts no second review
- **WHEN** the reviews of the pull request hold a review of the session login with the marker of the first reviewer, the judged head and the issue text
- **THEN** the step posts the review of the second reviewer only

### Requirement: The facts of a pull request decide the verdict before a model
The step SHALL read the facts first: the check runs of the head, the merge state, the labels, the item and its record, the files of the diff, the merged related pull requests since the merge base, the review threads and the open findings of a plan. A closed item, a changed issue text or merged work on the change folder SHALL give issue changed. A conflict, a failed check, an open finding, a thread or an incomplete change SHALL give needs fix.

#### Scenario: An issue text edit after the plan is issue changed
- **WHEN** the hash of the issue text is not the recorded `stage.text_hash`
- **THEN** the verdict is issue changed and the model gets no request

#### Scenario: A failed check leaves fix-checks
- **WHEN** a check that is not of CI infrastructure failed on the head of a delivery
- **THEN** the verdict is needs fix with the due fix `fix-checks`, the evidence names the check, and the model gets no request

#### Scenario: A plan that needs a fix leaves fix-checks
- **WHEN** a plan has a conflict, a failed check or the label `verdict/fix-implementation`
- **THEN** the verdict is needs fix with the due fix `fix-checks`

#### Scenario: Checks that run give no verdict
- **WHEN** a check still runs, the head reports no check run, or only CI infrastructure failed
- **THEN** the step returns `wait` and writes nothing

### Requirement: Review command phase and work options
The `devops roadmap step review` command SHALL accept `--phase prepare`, `--phase agent`, `--phase publish` and `--work <dir>`.

#### Scenario: The review command parses each phase and the work folder
- **WHEN** A test builds the review command with `--pull 12 --head <40-char sha> --phase agent --work <tmp>`.
- **THEN** The parse succeeds, and the options hold phase `agent` and work directory `<tmp>`.

### Requirement: Prepare writes the review input
The `prepare` phase SHALL clone the repository and write the review input under `--work`.

#### Scenario: Prepare fills the work directory
- **WHEN** A test runs the `prepare` phase with a fake clone and an empty temporary work directory.
- **THEN** The work directory holds the review input file, the command exits 0, and it writes one JSON result line.

### Requirement: Agent holds no App key
The `agent` phase SHALL run the review judge and write the verdict under `--work`, and it MUST hold no App key.

#### Scenario: The agent phase runs with no App key
- **WHEN** A test runs the `agent` phase with `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` unset and a prepared work directory.
- **THEN** The phase writes the verdict file under the work directory, exits 0, and the judge process environment holds no `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`.

### Requirement: Publish writes the verdict
The `publish` phase SHALL read the verdict, write the verdict label and the comment, and push the discard branch when the verdict discards the pull request, and it MUST hold the App key.

#### Scenario: Publish posts the verdict and the branch
- **WHEN** A test runs the `publish` phase with a discard verdict in the work directory and a fake GitHub session.
- **THEN** The session gets one label write, one comment write and one push of the discard branch.

### Requirement: Job args follow the admission policy
The review Job SHALL give each container args that end with `--phase <name> --work /run/roadmap`, with one `--phase` and one `--work`.

#### Scenario: Each container ends with its phase and the run folder
- **WHEN** A test builds the review Job for one due review.
- **THEN** The args of `prepare`, `agent` and `publish` each end with `--phase <container name> --work /run/roadmap`, and hold no other `--phase` or `--work`.

### Requirement: Launcher reads due reviews
The launcher SHALL read the due reviews from `WatchRoundResult.review_due` and create one runner Job for each.

#### Scenario: A due review starts one review Job
- **WHEN** A test runs one watch round with one due review and a fake cluster.
- **THEN** The fake cluster gets one Job create whose args hold `roadmap step review`, `--pull <n>` and `--head <head>`.

### Requirement: Review mode sets confirm and Job creation
The launcher SHALL add `--confirm` only when `roadmap.review.mode` is `on`; it MUST omit it in mode `plan` and create no Job in mode `off`.

#### Scenario: The review mode sets the confirm flag and the Job
- **WHEN** A test runs the launcher for each mode `on`, `plan` and `off` with one due review.
- **THEN** The `on` Job holds `--confirm`, the `plan` Job holds no `--confirm`, and mode `off` makes no Job create.

### Requirement: Job name holds pull and head
The review Job name SHALL hold the pull number and the head SHA, and the launcher MUST treat a 409 for the same head as a started review.

#### Scenario: A repeated create for the same head gets a conflict
- **WHEN** A test creates the review Job twice for the same pull number and head SHA with a fake cluster that keeps the first Job.
- **THEN** The Job name holds `12` and the 40 characters of the head SHA, its length is at most 63 characters, and the second create reports the review as started.

### Requirement: Job clone and credential isolation
The review Job SHALL get the clone of the pull request repository and the App credential of that one repository through `require_runner`.

#### Scenario: The Job gets one repository clone and credential
- **WHEN** A test builds the review Job for a pull request whose discard branch is on one repository.
- **THEN** The Job clone names the pull request repository, `prepare` and `publish` read `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `agent` reads `DEVOPS_CLI_AI_API_KEY`, and `prepare` and `publish` read no `DEVOPS_CLI_AI_API_KEY`.

### Requirement: Stop outside a runner
The review step MUST exit 1 with a JSON result line that names the stop of `require_runner` when no runner environment holds it.

#### Scenario: A run outside a runner stops
- **WHEN** A test runs `devops roadmap step review --pull 12 --head <40-char sha> --confirm` with no runner environment.
- **THEN** The command exits 1, and its JSON result line holds the stop that `require_runner` gives.

### Requirement: Plan mode ledger guard
In mode `plan`, the launcher SHALL record the head of each started review in the watch row, and it MUST start no second Job for a head that the row holds.

#### Scenario: A judged head starts one review in plan mode
- **WHEN** A test runs two watch rounds on the same head in mode `plan`, and the fake cluster deletes the first Job between the rounds.
- **THEN** The fake cluster gets one create call, and a third round on a new head gets a second create call.

### Requirement: The judge sends the AI API key to the gateway
The model judge of the step SHALL send the AI API key of the configuration (`ai.api_key`, `DEVOPS_CLI_AI_API_KEY`) with its request to the configured gateway. A review whose model call ends with HTTP 401 because the judge sent no key SHALL NOT happen when the key is set.

#### Scenario: The judge builds its client with the key
- **WHEN** a test sets `DEVOPS_CLI_AI_API_KEY`, builds the judge with no client, and asks it for a verdict
- **THEN** the client factory gets that key as `api_key`

#### Scenario: A pod that holds the key gets a model verdict
- **WHEN** an agent reads the next `review-*` pod after the release, `kubectl -n devops logs <pod> -c agent`
- **THEN** the log ends `"result": "ok"`, and the `publish` log has `source=model`

### Requirement: Two reviewers judge each head and neither sees the other
The step SHALL ask each reviewer in model calls of its own, with its own prompt and its own task, and SHALL put no reply of one reviewer in the request of the other. The code default of each of the two tasks SHALL set a `reasoning_effort`. The pull request SHALL get the strongest verdict of the two: issue changed, then discard, then needs fix, then mergeable. When one call or one run with read tools fails, the step SHALL write no verdict.

#### Scenario: One defect holds the pull request
- **WHEN** the reviewer of the issue answers mergeable for a delivery and the reviewer of defects answers needs fix with a place in the diff
- **THEN** the verdict is needs fix, the step posts two COMMENT reviews, and only the second one names the defect

#### Scenario: Two clean reviews
- **WHEN** the two reviewers answer mergeable for a draft delivery
- **THEN** the verdict is mergeable and the step marks the draft ready

#### Scenario: One reply gives no verdict
- **WHEN** the verdict file of the agent phase holds the reply of one reviewer only
- **THEN** the step returns `failed` and writes no review and no label

### Requirement: A reviewer quotes code with single quotes
The system prompt of each of the two reviewers SHALL tell the model to write no double quote inside a text of the reply, and to write a single quote in its place. A double quote ends the text of a JSON reply, so the fix agent would get half of a finding.

#### Scenario: The prompts hold the rule
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review_judge.py` loads `roadmap_review_pull.md` and `roadmap_review_defects.md`
- **THEN** each prompt says `Do not write a double quote inside a text of the reply`

### Requirement: Only a verdict that is not mergeable counts a round
The step SHALL raise `review.rounds` by one for a verdict other than mergeable, and SHALL leave it for mergeable.

#### Scenario: A new head after a clean review
- **WHEN** a pull request with no failed round gets the verdict mergeable on its head
- **THEN** `review.rounds` is 0

### Requirement: The reviewer of the issue gets the criteria that the diff does not name
The step SHALL give the reviewers of a delivery, in `unnamed_criteria`, each acceptance criterion of the issue whose text no Markdown file under `openspec/` and no Python file under `tests/` of the diff holds, with white space folded and case ignored. A missing text alone SHALL give no verdict. The list of a plan SHALL be empty.

#### Scenario: A criterion in other words
- **WHEN** the issue of a delivery holds two criteria, and a test file of the diff holds the text of the first only
- **THEN** the case of the reviewers names the second criterion, and no rule gives a verdict

### Requirement: The reviewers get the comments of persons on the issue
The step SHALL give the two reviewers, in `comments`, the comments that persons with write access wrote on the issue, oldest first, each with its author and its time. It SHALL leave out a comment of another account and a comment of a job of the Service. When the comments have more than 8,000 tokens, the newest comments that fit SHALL stay whole, and each older comment SHALL get one line with its first words. The request for an issue with no such comment SHALL hold no key `comments`.

#### Scenario: A correction on the issue
- **WHEN** a person with write access corrects the work in a comment on the issue before the review of a head
- **THEN** the request of each of the two reviewers holds the text of that comment

#### Scenario: A comment of another account
- **WHEN** an account with no write access writes on the issue
- **THEN** no request holds the text of that comment

### Requirement: Review Job deadline stays below the container-waiting alert window
The review Job SHALL set `spec.activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, greater than 0 and at most 3300 seconds, so the Job controller ends the Job before the 3600-second `KubeContainerWaiting` window.

#### Scenario: A review Job spec has a deadline below 3600 seconds
- **WHEN** a test builds the review Job with `review_unit` and `runner_job` from `k8s/devops/runner-sizes/base/cronjob-runner.yaml`
- **THEN** the Job spec sets `activeDeadlineSeconds` to `REVIEW_JOB_DEADLINE_SECONDS`, which is greater than 0 and at most 3300

### Requirement: Review Job keeps a positive completion TTL
The review Job SHALL keep the positive `ttlSecondsAfterFinished` of CronJob `devops-cli-runner` so Kubernetes deletes the Job and its pod after it ends.

#### Scenario: A built review Job keeps the template completion TTL
- **WHEN** a test builds the review Job with `review_unit` and `runner_job` from a CronJob template that sets `ttlSecondsAfterFinished: 86400`
- **THEN** the Job spec sets `ttlSecondsAfterFinished` to 86400

#### Scenario: The runner CronJob keeps its completion TTL
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "devops-cli-runner") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 86400)'` runs
- **THEN** the command exits 0 and prints the CronJob

### Requirement: A search with read tools finds the texts that a plan leaves opposite
For a plan, the phase `agent` SHALL make one search after the two reviewers, with the prompt `roadmap_review_search.md` and the task `ai.tasks.review_defects`. It SHALL look for texts that say the opposite and for callers that break and that the plan does not name. It SHALL hold only the tools `search_code`, `list_files` and `read_file` on the clone at the judged head. A blocking claim that does not hold SHALL join the statements for defects. A pull request with code SHALL get no search.

#### Scenario: The search reads the head of a plan
- **WHEN** the work tree of the clone holds another text than the judged head and the search of a plan reads the file
- **THEN** the tool gives the text of the judged head, and the search gets the tools `search_code`, `list_files` and `read_file` and no other tool

#### Scenario: A small claim is no statement
- **WHEN** the two reviewers answer mergeable for a plan, and each claim of the search is small or holds
- **THEN** the phase makes no confirm run and the verdict is mergeable

#### Scenario: A delivery gets the two reviewers only
- **WHEN** the phase `agent` reviews a delivery and no reviewer asks for a fix
- **THEN** it makes the two runs of the reviewer of defects and no other run with tools

### Requirement: A confirm run decides each needs fix
When a review asks for a fix, the phase `agent` SHALL give each statement, with an id, to one confirm run with read tools and the prompt of the kind (plan or delivery). A review SHALL keep needs fix unless the run calls each of its statements false or small. The run SHALL get one more turn for ids with no answer. A statement that still has none SHALL stay, and an unknown id SHALL count for nothing. An issue changed and a discard with evidence in the diff SHALL stand.

#### Scenario: False and small statements do not stop the plan
- **WHEN** the confirm run answers false or small for each statement of the reviews of a plan
- **THEN** the verdict is mergeable

#### Scenario: A statement with no answer stays
- **WHEN** the confirm run gives no answer for one statement and one answer for an unknown id, also after one more turn
- **THEN** the review of that statement keeps needs fix and names the statement

#### Scenario: The second turn gives only the missing answer
- **WHEN** the first reply of the confirm run answers false for one of two statements, and the reply of the one more turn answers false only for the other
- **THEN** both answers count, and the verdict is mergeable

#### Scenario: A discard stands
- **WHEN** the reviewer of defects answers discard with evidence in the diff and the confirm run confirms a claim of the search
- **THEN** the verdict is discard, and the review for defects also names the claim

#### Scenario: False and small statements do not stop a delivery
- **WHEN** the confirm run answers false or small for each statement of the reviews of a delivery
- **THEN** the verdict is mergeable

#### Scenario: The statements of both reviewers of a delivery
- **WHEN** the reviewer of the issue and one run of the reviewer of defects ask for a fix of a delivery
- **THEN** one confirm run gets the statements of both, and only the ones that it does not call false or small stay

### Requirement: The confirm run gets a claim as the statement that it does not hold
The phase SHALL give each claim of the search or of the premise run to the confirm run with the words `This does not hold:` before it. A claim says what must be true for the plan to be right, but the search also writes claims that name the defect. The prompt of the confirm run SHALL tell it to judge the effect of such a claim.

#### Scenario: A claim of the search
- **WHEN** the search gives one blocking claim that does not hold
- **THEN** the request of the confirm run holds `This does not hold:` and the text of the claim after it

### Requirement: A review names the statements that the confirm run decided
A review that keeps needs fix SHALL name only the statements that stay, each one at a file of the diff with its place and its effect. It SHALL keep the reason of the reviewer when a statement of the reviewer stays. A review that becomes mergeable SHALL name the statements that were not confirmed, each one with the answer false or small. A review names at most 10 statements.

#### Scenario: A confirmed claim stops the plan
- **WHEN** the two reviewers answer mergeable for a plan, the search gives one blocking claim that does not hold, and the confirm run confirms it as blocking
- **THEN** the verdict is needs fix, and the review for defects names a file of the plan, the claim, its place and its effect

#### Scenario: A mergeable review names what was not confirmed
- **WHEN** the confirm run answers false for the statement of one reviewer and small for a claim of the search
- **THEN** the review of that reviewer names the statement with `false`, and the review for defects names the claim with `small`

### Requirement: Each run with read tools of a review has a budget
The search, each run of the reviewer of defects of a delivery and the confirm run SHALL each stop at 60 model requests, 120 tool calls or `roadmap.review.token_budget` tokens. In the trials, the median search used 3.1 million input tokens and 375 seconds, and the median run of the reviewer of defects used 2.0 million and 248 seconds.

#### Scenario: A run goes over its budget
- **WHEN** the search, a run of the reviewer of defects or the confirm run uses all its requests or tokens and gives no reply
- **THEN** the verdict file holds the status `limit_reached`, and the step writes no review and no label

### Requirement: A run with read tools that fails gives no verdict
A run with read tools that ends with an error SHALL give a failed review with the class that `failure_class_of` gives for the error, and never mergeable. The same result SHALL come when the clone does not hold the judged head. A run that stops at its budget has the status `limit_reached`.

#### Scenario: A run ends with an error
- **WHEN** the gateway gives an error to the search of a plan, to one of the two runs of the reviewer of defects of a delivery, or to a confirm run
- **THEN** the verdict file holds the status `failed` and no reply, and the step writes no review and no label

#### Scenario: The clone does not hold the head
- **WHEN** git cannot read the judged head in the clone
- **THEN** the phase makes no run with read tools and the review fails

### Requirement: A failed model call writes the class of its error
The result line of a review whose model call failed SHALL hold the class that `failure_class_of` gives for the error of the call. The `agent` phase SHALL write that class in the field `failure_class` of the verdict file, and the `publish` phase SHALL write it in the result line. A verdict file with no class SHALL give `provider`.

#### Scenario: The output token limit cuts the reply in the run in one step
- **WHEN** the judge raises `OutputTokenLimitError` in `run_review`
- **THEN** the result line holds `class=output_cap infra=false`

#### Scenario: The output token limit cuts the reply in the run in phases
- **WHEN** the judge raises `OutputTokenLimitError` in the `agent` phase, and the `publish` phase reads the verdict file
- **THEN** the result line holds `class=output_cap infra=false`

#### Scenario: Another model call fails
- **WHEN** the judge raises `AIKeySpendLimitError` or `AIClientError`, in the run in one step or in phases
- **THEN** the result line holds `class=spend_limit infra=true` or `class=provider infra=true`

#### Scenario: A verdict file with no class
- **WHEN** the `publish` phase reads a verdict file with the status `failed` and no `failure_class`
- **THEN** the result line holds `class=provider infra=true`

### Requirement: The review step holds a draft with a defects record
The review step SHALL mark a draft pull request ready only when its current head has no open `defects` review record.

#### Scenario: Review step of a draft with a defects record
- **WHEN** a test on the GitHub API fake runs the review step for a draft pull request whose current head has a `defects` review record and whose verdict is mergeable
- **THEN** the review step leaves the pull request a draft and runs no `gh pr ready`

### Requirement: The reviewer of defects of a delivery reads the clone in two runs
For a delivery, the phase `agent` SHALL ask the reviewer of defects in two runs with the prompt `roadmap_review_delivery.md` and the tools `search_code`, `list_files` and `read_file`, which read the clone at the judged head and write nothing. No run SHALL get the reply of another. The prompt SHALL ask for each defect that needs a fix before the merge. The reviewer of the issue SHALL read the diff only.

#### Scenario: The runs read the judged head
- **WHEN** the work tree of the clone holds another text than the judged head and a run reads the file
- **THEN** the tool gives the text of the judged head, and the run gets the three read tools and no other tool

#### Scenario: No run sees the reply of another
- **WHEN** the phase `agent` reviews a delivery
- **THEN** the two runs get the same request, and it holds no reply of a reviewer

### Requirement: One reply holds the defects of the two runs
The reviewer of defects SHALL have one reply with the strongest verdict of its two runs, and with the reasons and the evidence of each run that does not answer mergeable. The evidence SHALL take turns between the runs up to 10 places. A discard with no evidence in the diff SHALL count as needs fix before the replies are joined. The reason of a run with no evidence SHALL be one line of the evidence.

#### Scenario: Each run names ten places
- **WHEN** each of the two runs answers needs fix with ten places, and the confirm run confirms them as blocking
- **THEN** the review for defects names the first five places of each run and the reason of both

#### Scenario: One run finds a defect
- **WHEN** one run answers mergeable and the other one answers needs fix, and the confirm run confirms its statement
- **THEN** the verdict is needs fix and the review for defects names the defect

#### Scenario: One run gives no place
- **WHEN** one run asks for a fix with a reason and no place, the other one names two places, and the confirm run calls only these two false
- **THEN** the verdict is needs fix, and the review for defects names the reason of the first run

#### Scenario: A discard does not use the evidence of the other run
- **WHEN** one run answers discard with no place in the diff and the other one answers needs fix with a place
- **THEN** the verdict is needs fix
