# roadmap-pr-review Specification

## Purpose
The step `devops roadmap step review` gives each open bot pull request one verdict of the review gate (mergeable, needs fix, discard plan, discard implementation, issue changed), records it as a verdict label that the grades read, and takes the next action of the verdict, so a bot pull request does not wait for a person to find out what it needs.

## Requirements

### Requirement: The model decides only what the facts leave open
When no rule applies, the step SHALL ask the model of the task `ai.tasks.review`, whose code default is DeepSeek, whether the diff does what the plan and the issue ask. The step SHALL keep only evidence that names a file of the diff, and a discard with no such evidence SHALL become needs fix. A request over `roadmap.review.token_budget` SHALL send nothing and fail with the class `limit_reached`.

#### Scenario: A discard with no evidence becomes needs fix
- **WHEN** the model answers discard and names no file of the diff
- **THEN** the verdict is needs fix

#### Scenario: A request over the cap sends nothing
- **WHEN** the request of the review is over `roadmap.review.token_budget`
- **THEN** the judge raises an error that names the setting and sends no model request

### Requirement: The step writes one verdict and its next action
With `--confirm` in the mode `on`, the step SHALL read the head again, post one COMMENT review with the verdict, reason and evidence, and set the verdict label of the kind of the pull request. Mergeable SHALL mark a draft ready with the judged head; needs fix and issue changed SHALL make a draft again of a pull request that a bot marked ready. A discard of the model alone SHALL only label and review: an agent decides the close, and a second agent checks it (`SECURITY.md`, Agent Steps).

#### Scenario: Mergeable marks the draft ready
- **WHEN** the verdict of a draft delivery is mergeable
- **THEN** the step labels it `verdict/mergeable`, removes its other own verdict labels, posts a COMMENT review, marks it ready, and counts one verdict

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
The step SHALL send no request in the mode `off`, and SHALL write nothing without `--confirm` or in the mode `plan`. It SHALL skip a pull request whose head moved from `--head`, or whose item a live runner Job or stage Job holds. It SHALL stop on a pull request of a person or a claim label other than `owner/service`. It SHALL run the rules on each call and ask the model once for each head and issue text. At `roadmap.review.rounds` verdicts it SHALL leave it to an agent and a second agent.

#### Scenario: The mode off sends no request
- **WHEN** `roadmap.review.mode` is `off`
- **THEN** the step returns `skipped` and sends no request

#### Scenario: Without confirm the step plans
- **WHEN** the step runs without `--confirm`
- **THEN** it returns the verdict and the action that it would take, and writes nothing

#### Scenario: A live runner Job skips the review
- **WHEN** the record of the item names an implement Job with no recorded state
- **THEN** the step returns `skipped` with no model request and no comment

#### Scenario: The cap of verdicts leaves the pull request for an agent
- **WHEN** the pull request has 3 verdicts
- **THEN** the step posts one comment that gives the next step to an agent and the check to a second agent, returns `capped`, and asks no model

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

### Requirement: A criterion with no plan entry, spec or test needs a fix
The step SHALL give needs fix to a delivery when an acceptance criterion of the issue has no file in the diff that names it: a Markdown file under `openspec/` or a Python file under `tests/` whose text, with white space folded and case ignored, holds the text of the criterion. The step SHALL name each unmapped criterion in the evidence, and SHALL not run this rule for a plan.

#### Scenario: A criterion that no file of the diff names
- **WHEN** the issue of a delivery holds two acceptance criteria and the diff changes a test file that holds the text of the first and no file that holds the text of the second
- **THEN** the verdict is needs fix, the evidence names the second criterion, and the model gets no request

#### Scenario: Each criterion is named
- **WHEN** each acceptance criterion of the issue of a delivery is in the `tasks.md` or in a test file that the diff changes
- **THEN** the criterion rule gives no verdict and the other rules and the model decide

#### Scenario: A plan is not checked
- **WHEN** the pull request is a plan and its issue holds an acceptance criterion that no file of the diff names
- **THEN** the criterion rule gives no verdict

### Requirement: The review is a COMMENT review of the judged head and never approves
The step SHALL post its verdict as one pull request review with the event `COMMENT` and the judged head as its commit. The step SHALL send no review with the event `APPROVE` or `REQUEST_CHANGES`, and SHALL post no second review for a head and issue text that a review of the session login already names.

#### Scenario: A failed check posts a COMMENT review and no approval
- **WHEN** a check failed on the head of a delivery and the step writes the verdict
- **THEN** the step sends one `POST` to the reviews of the pull request with the event `COMMENT` and the judged head, and sends no request with the event `APPROVE`

#### Scenario: A repeated head posts no second review
- **WHEN** the reviews of the pull request hold a review of the session login with the marker of the judged head and issue text
- **THEN** the step posts no second review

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
