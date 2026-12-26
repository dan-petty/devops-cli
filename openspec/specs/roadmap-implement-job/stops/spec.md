# roadmap-implement-job/stops Specification

## Purpose
How an implement item stops: the Blocked state, the stop comment and its failure class, the clears of a stop, the amendments, the returns to New, and the conflict and premise stops.

## Requirements

### Requirement: A stopped item is Blocked and the job does not retry it
When the rebase, the run of the agent, the push or the readiness of the draft stops the item, the job SHALL post a comment that starts with the marker and names the step, the reason and the last message of the agent, SHALL set Status to Blocked, and SHALL record `implement.stopped` with the step. A stop in the agent phase SHALL push nothing. The job SHALL NOT run the item again until a clear rule removes the record. The job SHALL go on to the next selected item.

#### Scenario: A step stops
- **WHEN** the agent ends with no commit
- **THEN** the Status is Blocked, the comment holds the reason and the last message of the agent, and `origin` keeps the branch as it was

#### Scenario: A conflict on the rebase before a push
- **WHEN** the default branch holds a change that conflicts with a commit of the branch, and no rule settles it
- **THEN** the agent phase aborts the rebase, `publish` pushes nothing, the Status is Blocked, and `implement.stopped` is `rebase`

### Requirement: The stop comment cuts a long reason
The job SHALL cut the reason of a stop to `CONST_ROADMAP_IMPLEMENT_REASON_CHARS` characters after it masks secrets in it, so that the stop comment stays below the limit of GitHub.

#### Scenario: A reason that is too long
- **WHEN** a step stops with a reason longer than `CONST_ROADMAP_IMPLEMENT_REASON_CHARS` characters
- **THEN** the comment holds the first `CONST_ROADMAP_IMPLEMENT_REASON_CHARS` characters of the reason

### Requirement: A stop that no rule clears lists its comments only after a change
The round SHALL list the comments of a Blocked stop only when the `updated_at` of the issue is not the one of the last listing that the process holds for it, and SHALL read the issue again only when a rule holds.

#### Scenario: Three stops that nothing clears
- **WHEN** three items are Blocked and no rule clears them, in the first round of a process
- **THEN** the round sends three listings of comments and reads no issue

#### Scenario: A later round with no change
- **WHEN** a later round finds the same three stops with the same `updated_at`
- **THEN** the round sends no listing of comments

#### Scenario: A retry after the first round
- **WHEN** the owner comments `implement: retry` on one of the stops
- **THEN** the next round lists the comments of that issue only, and clears its stop

### Requirement: The Service counts the failures by class
When a round reports a Job that left a stop, the Service SHALL add 1 to `devops_cli_service_implement_failures_total` with the labels `class` and `repo` of the round. A Job with no result SHALL get the class of the tail of its log. The report SHALL name that class and the action left, and the round SHALL record the class in `implement.failure`. A Job of the class `job_start_failed` that is no stop SHALL add 1 with no `implement.failure`. A Job that ended with a result SHALL add nothing.

#### Scenario: A stop of the runner
- **WHEN** a round of `example/app` reports a Job whose item holds the stop with the class `parser`
- **THEN** the counter for `parser` and `example/app` grows by 1, the counter for `oom` does not change, and a second round adds nothing

#### Scenario: A Job with no result
- **WHEN** a round of `example/app` reports a Job that failed and left the item In Progress, and its log holds "out of memory"
- **THEN** the item is Blocked with `implement.failure` `oom`, the report names the class and the action left `raise_limit`, and the counter for `oom` and `example/app` grows by 1

#### Scenario: A Job with a result
- **WHEN** a round reports a Job that succeeded and left the item In Review
- **THEN** no counter changes

#### Scenario: A Job that failed at its start
- **WHEN** a round of `example/app` reports a Job of the class `job_start_failed` that is no stop
- **THEN** the counter for `job_start_failed` and `example/app` grows by 1, and the record holds no `implement.failure`

### Requirement: One shared definition lookup reports a definition at a commit
The stage job and the refine context SHALL use `definition_lines` of `src/devops_cli/roadmap/premise.py`. A Python file defines a name with a `def`, a `class` or an assignment line. If no Python file defines it, a file of another language defines it when its tree-sitter grammar finds a symbol of that name. A Markdown file defines nothing. A lookup that reads only some files that name it and finds no definition SHALL be undecided. `defines` reports a list that is not empty.

#### Scenario: Both jobs get the definition lines from one function
- **WHEN** The stage job probes a cited identifier and the refine context reads the same one at the same commit
- **THEN** Both jobs get the same definition lines from `definition_lines` of `src/devops_cli/roadmap/premise.py`.

#### Scenario: The check writes nothing
- **WHEN** The stage job probes an identifier
- **THEN** The check runs only read-only git commands and the worktree holds no change.

#### Scenario: A Rust function
- **WHEN** the commit holds `src/scout.rs` with `fn scout_reaches_target() {` on line 4, and `src/main.rs`, which calls the function
- **THEN** `definition_lines` gives only line 4 of `src/scout.rs`

#### Scenario: A shell function
- **WHEN** the commit holds `scripts/deploy.sh` with `setup_node() {` on line 2
- **THEN** `definition_lines` gives line 2 of `scripts/deploy.sh`

#### Scenario: A call and a heading are no definition
- **WHEN** only a Rust call and a Markdown heading name `scout_reaches_target`
- **THEN** `definition_lines` gives no line

#### Scenario: A Python definition costs one command
- **WHEN** a Python file and a Rust file define the name
- **THEN** `definition_lines` gives the Python line and runs one git command

#### Scenario: A cut read that finds no definition is undecided
- **WHEN** 21 Rust files call `shared_helper`, and only `src/z_util.rs`, which is after them in path order, defines it
- **THEN** `definition_lines` gives None, not an empty list

### Requirement: The job writes how its run ended
`publish` SHALL write `implement.result` as the last mark of the write that ends each run of an item: `drafted` at the draft pull request, `stopped` for a stop, `yielded` for a claim, and `skipped` for a left-out item. `prepare` SHALL clear the key. A later `publish` of the same run SHALL write nothing and give the result.

#### Scenario: A run that a claim ended
- **WHEN** a person claims the item while the agent runs
- **THEN** the record holds `implement.result` equal to `yielded`

#### Scenario: A run that stops
- **WHEN** the agent ends with no commit
- **THEN** the record holds `implement.result` equal to `stopped`, written after `implement.stopped`

#### Scenario: A second publish of a stopped run
- **WHEN** `publish` of a run stopped the item, and `publish` runs again on the same run folder
- **THEN** the second `publish` gives `stopped`, pushes nothing and posts no comment

#### Scenario: A stale result
- **WHEN** a new Job starts on an item whose record holds `implement.result` equal to `drafted`, and the Job is killed in its agent phase
- **THEN** the record holds no `implement.result`

#### Scenario: A Job of the Service that left its item out
- **WHEN** `prepare` left the item out, and the record names a Job that no round reported and holds no `implement.result`
- **THEN** `publish` records `implement.result` equal to `skipped` and posts no comment

#### Scenario: A left-out run that the record does not name
- **WHEN** `prepare` left the item out, and the record names no unreported Job or holds a result
- **THEN** `publish` changes nothing in the record

### Requirement: The report reads the exit status of the pod before it classifies a failure
The report of an ended Job SHALL read the terminated exit status of the container of the Job's pod and the reason of that termination, from `state` and then from `lastState`, and SHALL pass them to `classify_failure`. A stall SHALL keep the exit status 143. A pod with no terminated state SHALL leave the class to the log. The exit status 137 SHALL give `oom` only when the reason of the container is `OOMKilled` or when the status has no container reason.

#### Scenario: A killed container with an empty log
- **WHEN** the pod of the Job holds a terminated container with exit status 137 and the reason `OOMKilled`, and the log is empty
- **THEN** the class is `oom`, the item stops as `job`, and the Service makes no continuation Job

#### Scenario: A restarted container whose last state terminated
- **WHEN** the state of the container holds no terminated state and its last state holds exit status 137 and the reason `OOMKilled`
- **THEN** the class is `oom`

#### Scenario: A pod with no terminated state
- **WHEN** the pod status holds no terminated state and the log holds the text of another failure
- **THEN** the class comes from the log

#### Scenario: A container killed with no reason of memory
- **WHEN** the pod has no reason, and its container terminated with exit status 137 and the reason `Error`
- **THEN** the class is not `oom`, and it comes from the log

### Requirement: The report gives an evicted pod the class of its cause
The report of an ended Job SHALL read the reason and the message of the Job's pod and SHALL pass them to `classify_failure`. A pod with the reason `Evicted` whose message names a volume, a container or a pod over its own storage limit SHALL give `limit_reached`, and the report SHALL quote the message. A pod with the reason `Evicted` for a node low on a resource SHALL give `ci_infra`.

#### Scenario: A pod evicted for its home volume
- **WHEN** the pod has the reason `Evicted` and the message `Usage of EmptyDir volume "home" exceeds the limit "4Gi".`, its container terminated with exit status 137 and the reason `Error`, and the log is empty
- **THEN** the class is `limit_reached`, the item stops as `job`, the Service makes no continuation Job, and the report holds the message

#### Scenario: A pod evicted for a node low on a resource
- **WHEN** the pod has the reason `Evicted` and the message `The node was low on resource: ephemeral-storage.`
- **THEN** the class is `ci_infra`

### Requirement: A stop with a pull request writes the status comment there
When a run stops and `self.pull` is set after the push, the run SHALL write the stop text to the pull request. The stop text SHALL name the stopped step and the failure class, and the pull request SHALL hold one comment for the run.

#### Scenario: A stop at a task group
- **WHEN** a run of a Staged item stops at `group 2` after it pushed the commits of group 1
- **THEN** the pull request holds one comment whose body holds `Stopped at group 2.` and `Failure class:`

#### Scenario: A stop with an amendment
- **WHEN** a run that applied an amendment stops
- **THEN** the pull request holds one comment, and it holds the bullet of the amendment

#### Scenario: A stop with no pull request
- **WHEN** the run has no pull request after the push
- **THEN** it writes the issue comment and no pull request comment

#### Scenario: A repeated stop of the run
- **WHEN** the same run stops a second time and the pull request holds its status comment
- **THEN** the run updates that comment and posts no second one

### Requirement: The job checks the premise of every open behavior group before the first step
The job SHALL check the premise of each open behavior group once in a run, at the first group boundary, before the first step. An open group has a task that is not ticked. The check SHALL read the head of the checkout at that boundary. A later group boundary of the run SHALL make no premise check. The comment of the return SHALL say that the run made no model request and wrote no code.

#### Scenario: A false premise of a late group
- **WHEN** a plan has 3 groups, behavior group 3 adds a guard that the branch defines, and groups 1 and 2 are open
- **THEN** the job returns the item to New before the step of group 1: it makes no model request, pushes nothing, closes no pull request, and the comment names the guard and says that the run made no model request

#### Scenario: A guard of a group that passed in an earlier Job
- **WHEN** an earlier Job passed behavior group 1, which added `_delivery_title`, and group 2 is open
- **THEN** the job checks no premise of group 1, runs group 2, and ends the run at the draft

### Requirement: The stop records the action left in the record
The implement job SHALL record the action left in `implement.left_action` when a step stops.

#### Scenario: A stop with the action left amend
- **WHEN** A step stops with the class `plan_defect` and no action taken, whose action left is `amend`.
- **THEN** The job record of the issue holds `implement.left_action` with the value `amend`.

### Requirement: A retry and a clear rule remove the action left with the stop
A retry comment and each clear rule of the Service SHALL remove `implement.left_action` with `implement.stopped`.

#### Scenario: A retry comment on a stopped item
- **WHEN** A trusted person comments `implement: retry` on an item whose record holds `implement.stopped`, `implement.failure` and `implement.left_action`.
- **THEN** The job record holds none of `implement.stopped`, `implement.failure` and `implement.left_action`.

#### Scenario: A clear by digest on a stopped item
- **WHEN** The Service clears a stop of the class `ci_infra` by digest on an item whose record holds `implement.left_action`.
- **THEN** The job record holds neither `implement.stopped` nor `implement.left_action`.

### Requirement: The stop report is on the issue once
On a stop, the job SHALL post the stop comment on the issue before it writes the comment of the run on the pull request. The stop comment SHALL be the one copy of the stop report: the failed check with the end of its output, the failure class, the reason, the last message of the agent and the retry instructions.

#### Scenario: A stop after a push
- **WHEN** the agent of a Staged item with a draft ends with no commit
- **THEN** the stop comment on the issue holds the class and the reason, and the comment of the run on the pull request holds neither

### Requirement: The comment of a stopped run links the stop comment
When the pull request exists, the comment of a stopped run SHALL hold the line "Stopped at <step>. The stop report is on #<issue>: <url>." with the page of the stop comment, and the lines that only it holds: the warnings and the counts of the run.

#### Scenario: A stop after a push
- **WHEN** the agent of a Staged item with a draft ends with no commit
- **THEN** the comment of the run on the pull request holds the line with the page of the stop comment

#### Scenario: A run that finishes
- **WHEN** a run ends at the draft
- **THEN** the comment of the run on the pull request holds no stop line

### Requirement: A refused repeat gives the page of the earlier comment
The roadmap store SHALL give the page of a comment that it posts and say that it posted it. For a comment that it refuses as a repeat, it SHALL give the page of the earlier comment that holds the same text and say that it posted nothing. A stop comment that the store refuses SHALL be linked by that page.

#### Scenario: A refused repeat of a comment
- **WHEN** the store refuses a comment of a job as a repeat of its earlier comment
- **THEN** the store gives the page of the earlier comment and says that it posted nothing

### Requirement: The dry run lists the writes of a stop in order
The dry run of the implement job SHALL list the writes of a stop in this order: the comment on the item, the comment of the run on the pull request, the Status. It SHALL list the writes of a finished run in this order: the Status, the comment on the item.

#### Scenario: The plan of the writes
- **WHEN** a person reads the plan of `devops roadmap implement --dry-run`
- **THEN** the writes under the condition of a stop list the comment on the item, the comment of the run and the Status, in that order

### Requirement: A retry of a person clears one stop
A comment `implement: retry` of a trusted person SHALL clear one stop. The comment of the clear SHALL follow the retry, so a later stop SHALL wait for a new retry, and the round SHALL create no Job for it.

#### Scenario: A second stop after a retry
- **WHEN** the runner stops an item, the owner comments `implement: retry`, the round clears the stop and creates a Job, and the runner of that Job stops the item again
- **THEN** the item stays Blocked, the round created two Jobs in all, and one comment names the retry rule

### Requirement: The stop comment names the class and the action left
The stop comment of the job SHALL name the failure class, the action taken and the action left, before the reason. The job SHALL record the class in `implement.failure` with `implement.stopped`, and SHALL write one line with the class and the action left to its log. A retry of a person and a clear rule of the Service SHALL remove `implement.failure` with `implement.stopped`.

#### Scenario: Repair rounds that did not pass a hook
- **WHEN** a hook still fails after 3 repair rounds and its output names `ruff`
- **THEN** the comment holds the class `lint`, the action taken `repair` with 3 rounds, and the action left `wait`

#### Scenario: A retry
- **WHEN** a trusted person comments `implement: retry` on a stopped item and the job takes it
- **THEN** `implement.failure` is removed with `implement.stopped`

### Requirement: A stop site passes the class of its cause
Each stop of the job whose cause has a class SHALL pass that class, and the stop comment and `implement.failure` SHALL hold it. The classifier SHALL NOT decide a class that a site passes. The words of the last message of the agent and the words of the task SHALL NOT change a class. A run with no commit SHALL pass `no_change_in_fix`, and a run that reaches a usage limit SHALL pass `limit_reached`.

#### Scenario: A run with no commit
- **WHEN** the agent ends with no commit and its last message says that the item is already implemented
- **THEN** the comment holds the class `no_change_in_fix` and `implement.failure` is `no_change_in_fix`

#### Scenario: A usage limit
- **WHEN** the run reaches `roadmap.implement.max_requests`
- **THEN** the class is `limit_reached` and the action left is `raise_limit`

### Requirement: A refused command stops as a refused tool
A `SecurityError` that ends an implement run SHALL give the stop the class `refused_tool`, not `ci_infra`. The action left SHALL be `wait`. The rule `digest` SHALL NOT clear the stop.

#### Scenario: A refused command
- **WHEN** a command of the run raises `SecurityError`
- **THEN** `implement.failure` is `refused_tool`, and the stop comment names the action left `wait` and the message

### Requirement: A conflict stop of the rebase names the files
When the rebase of the agent phase stops the item on a conflict, the job SHALL read the unmerged files with `git diff --name-only --diff-filter=U` before it aborts the rebase. The action left SHALL be `wait`, until #6640. The stop comment SHALL name each file, masked, at most `CONST_ROADMAP_IMPLEMENT_REASON_PATHS` paths.

#### Scenario: A conflict at the start of a run
- **WHEN** the staged branch conflicts with the default branch in a real git repository
- **THEN** the item stops with the class `conflict` and the action left `wait`, and the comment names each conflicted file

#### Scenario: A settle that fails
- **WHEN** a git command of the settle of a generated document fails
- **THEN** the agent phase aborts the rebase, the item stops with the class `conflict`, and `publish` pushes no tree of a half-done rebase

#### Scenario: A list above the limit
- **WHEN** the conflict holds more files than `CONST_ROADMAP_IMPLEMENT_REASON_PATHS`
- **THEN** the comment names the files up to the limit

#### Scenario: A secret in a path
- **WHEN** a conflicted file path holds a token that `mask_secrets` knows
- **THEN** the comment holds the masked path and not the token

### Requirement: The Service counts a failed Job with no result that it does not stop
When a round reports a Job that has the condition Failed and left no `implement.result` on an item that the round does not stop, such as an item that closed during the run, the Service SHALL add 1 to `devops_cli_service_implement_failures_total` with the class of the end of the Job and the `repo` of the round. It SHALL record no stop and write no comment.

#### Scenario: A failed Job of a closed item
- **WHEN** a round of `example/app` reports a Job that failed with no result, its item is closed, and its log holds "Cannot allocate memory"
- **THEN** the counter for `oom` and `example/app` grows by 1, the record of the item holds no `implement.stopped`, the item gets no comment, and a second round adds nothing

### Requirement: A retry from a person clears a stop immediately
A comment `implement: retry` of the owner, a member or a collaborator, made after the last comment of the job, SHALL clear the stop of a Blocked item in the next round. The comment of the Service SHALL name the retry rule.

#### Scenario: A retry when the runner image is unchanged
- **WHEN** an item is Blocked and the owner comments `implement: retry`
- **THEN** the round clears the stop, comments the retry rule, and creates a Job

#### Scenario: A retry from a stranger
- **WHEN** a user who is not the owner, a member or a collaborator comments `implement: retry`
- **THEN** the item stays Blocked

### Requirement: The clear rules hold no rule digest
`ClearRule` in `src/devops_cli/roadmap/stop_clear.py` SHALL hold the members `retry`, `continue` and `merged` only, and `clear_stops` SHALL hold no `digest` parameter.

#### Scenario: The member list and the signature of the stop pass
- **WHEN** a test reads `ClearRule` and the signature of `clear_stops` in `src/devops_cli/roadmap/stop_clear.py`
- **THEN** the member list is `["retry", "continue", "merged"]`, the signature holds no `digest` parameter, and the module holds no `_digest_decision`, no `_new_digest`, and no `_TemplateDigest`

### Requirement: The stop clear module text names three rules
The module text of `src/devops_cli/roadmap/stop_clear.py` MUST name the clear rules `retry`, `continue` and `merged`, and no rule `digest`.

#### Scenario: The search of the rule digest in the module text
- **WHEN** a test reads the source of `src/devops_cli/roadmap/stop_clear.py`
- **THEN** the source holds `retry`, `continue` and `merged`, and holds no word `digest`

### Requirement: A new runner image clears no stop
A new runner image SHALL clear no stop. The stop pass MUST clear no stop of class `provider` because the item records a Job digest. The rules `retry` and `merged` clear a stop of each class.

#### Scenario: A stop of class provider with a recorded Job digest
- **WHEN** a test calls `clear_stops` for an item with a stop of class `provider` at `group 1` and a recorded `implement.job_digest`, with no digest argument
- **THEN** the pass clears no item and writes no comment

### Requirement: The digest clear module is gone
The module `src/devops_cli/roadmap/digest_clears.py` MUST NOT exist and `src/devops_cli/roadmap/stage/stage.py` MUST read no `has_digest_clear`.

#### Scenario: The import of the digest clear module and the call in priority_order
- **WHEN** a test imports `devops_cli.roadmap.digest_clears` and reads the source of `src/devops_cli/roadmap/stage/stage.py`
- **THEN** the import raises `ModuleNotFoundError` and the source holds no `has_digest_clear`

### Requirement: The clear limits and the settings hold no digest clear field
`ClearLimits` in `src/devops_cli/roadmap/stop_clear.py` SHALL hold the field `continuations` only, and the settings model MUST hold no `digest_clears_per_class` and no `digest_clears_per_item`.

#### Scenario: The field list of ClearLimits and the settings model
- **WHEN** a test reads `ClearLimits` in `src/devops_cli/roadmap/stop_clear.py` and the model of `roadmap.implement` in `src/devops_cli/config/settings.py`
- **THEN** the field list is `("continuations",)` and the model holds no field `digest_clears_per_class` and no field `digest_clears_per_item`

### Requirement: No digest clear name stays in the tree
The source, the tests, the manifests, the documents and the spec SHALL hold no name `digest_clear`, no `has_digest_clear`, no `stop_clear_digest` and no `CONST_ROADMAP_STOP_CLEAR_COMMENT_WINDOW_HOURS`.

#### Scenario: The search of the names
- **WHEN** a check runs `git grep -niE "digest_clear|has_digest_clear|stop_clear_digest|CONST_ROADMAP_STOP_CLEAR_COMMENT_WINDOW_HOURS" -- src tests k8s docs openspec/specs CONTEXT.md`
- **THEN** the command prints no line

### Requirement: The Job line of a stop names its step, check, error and reason
`RunReport.stop` SHALL write one Job line that holds the failure class, the action left, the step key, the check name, the class name of the error and the reason. The reason SHALL be masked, cut to its first line and cut to 300 characters. Each error handler of the run (the rebase, the agent and the publish handler) SHALL give the class name of its exception to the stop as `StopFacts.error`.

#### Scenario: A stop with a secret in its reason
- **WHEN** a test calls `RunReport.stop` with the step `push`, the check `pre-commit`, and a reason that holds a secret, a second line and more than 300 characters
- **THEN** the Job line holds `Step: push`, `Check: pre-commit` and `Reason:` with the first line of the masked reason cut to 300 characters, and the secret value is not in the output

#### Scenario: Publish refuses a workflow file
- **WHEN** a test sends a `PublishRefusedError` through the publish handler of `implement_phases.py`
- **THEN** the Job line holds `Step: push` and `Error: PublishRefusedError`

### Requirement: The result line of a stop names its step and its error
The `stopped` result line of implement SHALL hold `step=<step key>` and `error=<exception class>` and no reason text. The runner SHALL record the step key in `implement.stop_step` and the error in `implement.stop_error`, and each clear of `implement.stopped` SHALL clear them. A stop that the runner did not record SHALL write `step=none` and `error=none`. The `stopped` line of the watch row for a delivery draft SHALL write `step=pull_request` and `error=none`.

#### Scenario: A stopped run at the pull request step
- **WHEN** a test reports an implement Job whose record holds the step key `pull_request` and the error `PublishRefusedError`
- **THEN** the line holds `step=pull_request` and `error=PublishRefusedError`, holds neither `pull request` nor `step=other`, and holds no reason text

#### Scenario: A stop that the runner did not record
- **WHEN** a test reports a stopped implement Job whose record holds no step key and no error
- **THEN** the line holds `step=none` and `error=none`

#### Scenario: A stop of the watch row
- **WHEN** the watch row stops the item of a delivery draft
- **THEN** its `stopped` line holds `step=pull_request` and `error=none`

### Requirement: A retry from a person gives the same head a new fix round
When a comment `implement: retry` clears a stop, the clear SHALL remove the end of the last fix-checks round and start the count of attempts again for each fix-checks unit that pushed no repair and each fix-conflict unit that did not resolve. A resolved fix-conflict unit SHALL keep its outcome. A continuation SHALL change no fix-checks or fix-conflict key.

#### Scenario: A retry of a stop for a failed check
- **WHEN** the fix-checks unit of a failed check of the head of a draft ended with no repair, its branch holds only commits of the App, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** the next round of the watch row creates the next attempt of that unit, with no implement Job before it and also while the cluster keeps the ended Jobs, and the row makes no second stop before the unit ends

#### Scenario: A retry of a stop for the reviews
- **WHEN** the fix-checks unit for the reviews of the head of a draft ended with no repair, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** after the next implement Job ends at the draft with the same head and the reviews ask for a fix again, the watch row creates the next attempt of that unit

#### Scenario: A retry after a pushed repair
- **WHEN** the item record holds `fix_checks.result` as `repaired`, and the owner comments `implement: retry`
- **THEN** the clear keeps `fix_checks.key`, `fix_checks.result` and that unit

#### Scenario: A continuation
- **WHEN** the Service continues a stop of the kind `job` with no comment of a person
- **THEN** the fix-checks keys of the item record stay as they are

#### Scenario: A retry of a unit that ended for its memory
- **WHEN** the fix-checks unit of a failed check of the head of a draft ended with the outcome `none` and the class `oom`, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** the next round of the watch row creates the next attempt of that unit with no implement Job before it

#### Scenario: A retry of an ended fix-conflict unit
- **WHEN** the fix-conflict unit of the head and base of a delivery draft ended without resolving, the watch row stopped the item, and the owner comments `implement: retry`
- **THEN** the clear restarts that unit and the next watch row round creates the next attempt of the unit with no implement Job before it

#### Scenario: A retry keeps a resolved fix-conflict unit
- **WHEN** the item record holds a fix-conflict unit with the outcome `resolved` or `no_conflict`, and the owner comments `implement: retry`
- **THEN** the clear keeps that unit unchanged

### Requirement: A Job that fails at its start gets the class job_start_failed
`classify_failure` SHALL return the class `job_start_failed`, with the action `retry`, when the text holds an error line of the CLI (`✗ <CODE>: `, with the code in capitals) and the caller supplies an empty result and 0 tokens. The names of the check tools in the text SHALL NOT change that class. The rule SHALL run after the rules of the causes and before the rules of the check tools. Evidence with no result or no token count SHALL NOT match the rule.

#### Scenario: A log with a pyright ignore warning and the error line
- **WHEN** the text quotes a source line with `# pyright: ignore[reportPrivateUsage]` and then holds the line `✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated`, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `job_start_failed` and `action_for` gives `retry`

#### Scenario: A real type error of a hook
- **WHEN** the text holds a real mypy error line and no error line of the CLI, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `types`

#### Scenario: A cause that an earlier rule finds
- **WHEN** the text holds an out-of-memory line and the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `oom`

#### Scenario: A Job that recorded tokens
- **WHEN** the text holds the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies an empty result and 40 tokens
- **THEN** the class is `ci_infra`

#### Scenario: A message with no error code
- **WHEN** the text holds the line `✗ Failed: the checks did not pass`, and the caller supplies an empty result and 0 tokens
- **THEN** the class is `ci_infra`

#### Scenario: A caller that reports no Job
- **WHEN** the text quotes `# pyright: ignore[reportPrivateUsage]` and holds the line `✗ UNEXPECTED_ERROR: any text`, and the caller supplies no result and no token count
- **THEN** the class is `types`, as before

### Requirement: A Job that fails at its start is no attempt of its item
For a Job of the class `job_start_failed`, the round SHALL give back the attempt in `implement.attempts` and add 1 to `implement.continuations`. It SHALL write no `implement.stopped`, no `implement.failure` and no `roadmap job result:` line. It SHALL set the item to Ready, or to Planned when the plan is on the default branch. The comment SHALL say that the item needs no `implement: retry`. With `roadmap.implement.continuations_per_item` continuations used, the Job SHALL be a stop.

#### Scenario: A Staged item
- **WHEN** the record holds 2 attempts, a round creates a Job for a Staged item, and the Job fails with the class `job_start_failed`
- **THEN** the item is Ready, `implement.attempts` is `2`, `implement.continuations` is `1`, and the record holds no `implement.stopped` and no `implement.failure`
- **AND** the log of the round holds no `roadmap job result:` line for the Job

#### Scenario: A Planned item
- **WHEN** the plan of the item is on the default branch and its Job fails with the class `job_start_failed`
- **THEN** the item is Planned

#### Scenario: One item whose Jobs all fail at their start
- **WHEN** `roadmap.implement.continuations_per_item` is 2, and the Jobs of the first due item fail three times with the class `job_start_failed`
- **THEN** the third report sets the item to Blocked with `implement.failure` `job_start_failed`, and its comment gives `implement: retry` as the action
- **AND** the test Job of the held lane takes the next due item

#### Scenario: A closed item
- **WHEN** the item closed during the run and its Job fails with the class `job_start_failed`
- **THEN** the round writes no comment and no Status, and the failure counts in the record of the failures in a row

### Requirement: Merged rule clears a plan pull request stop
The clear pass SHALL add the `ClearRule` value `merged` and SHALL clear a Service stop at step `pull request` when the stop names the plan pull request of the item and the change folder of the item is on the default branch. The clear SHALL remove the stop, set Status Planned, and post one comment that names the rule `merged` and the pull request.

#### Scenario: A stopped item whose plan pull request merged
- **WHEN** a test gives an open item with a stop at `pull request`, its plan pull request in `stage.pr`, no `implement.pr`, and its change folder in `planned`, and runs `clear_stops`
- **THEN** the stop is removed, the Status is Planned, and one new comment names the rule `merged` and the plan pull request

### Requirement: Merged rule keeps a stop without a merged plan
The `merged` rule SHALL keep a stop at `pull request` when the change folder of the item is not on the default branch.

#### Scenario: The change folder is not on the default branch
- **WHEN** a test runs `clear_stops` on the item with a stop at `pull request` and its plan pull request on record, with no change folder in `planned`
- **THEN** the item stays Blocked and the record keeps the stop

### Requirement: Merged rule keeps a delivery pull request stop
The `merged` rule MUST NOT clear a stop at `pull request` when the stop names a separate delivery pull request, or when a runner Job wrote the stop (`implement.stop_step` is on record), also when the plan of the item is on the default branch.

#### Scenario: A delivery pull request stop after the plan merge
- **WHEN** a test runs `clear_stops` on an item whose record holds `stage.pr`, a different `implement.pr`, and a stop at `pull request`, and whose change folder is in `planned`
- **THEN** the item stays Blocked and the record keeps the stop

#### Scenario: A runner Job stops before its delivery draft exists
- **WHEN** a test runs `clear_stops` on an item whose record holds `stage.pr`, no `implement.pr`, a stop at `pull request` and `implement.stop_step`, and whose change folder is in `planned`
- **THEN** the item stays Blocked, the record keeps the stop, and the pass posts no comment

### Requirement: Merged rule keeps a stop at another step
The `merged` rule MUST NOT clear a stop at a step other than `pull request`, also when the change folder of the item is on the default branch.

#### Scenario: A stop at another step with a merged plan
- **WHEN** a test runs `clear_stops` on an item with its change folder in `planned`, its plan pull request on record, and a stop at `group 1`
- **THEN** the item stays Blocked and the record keeps the stop

### Requirement: Merged rule keeps a claimed, held or person-set stop
The `merged` rule SHALL use `is_service_stop`, so a claimed item, a runner Job that holds the item and a Blocked label that a person set keep their stop.

#### Scenario: A claimed item and a held Job with a merged plan
- **WHEN** a test runs `clear_stops` on a claimed item and on an item that a runner Job holds, each with a stop at `pull request` whose plan pull request merged
- **THEN** both items stay Blocked and keep their stops

#### Scenario: A Blocked label that a person set with a merged plan
- **WHEN** a test replaces the Status label of an item with a plan pull request stop and a merged plan by a person-set Blocked label
- **THEN** the item stays Blocked and the clear pass sends no write for it

### Requirement: Merged rule sends no request for a stop it does not clear
The `merged` rule SHALL read the stop and the plan from the cached item and the `PlannedChanges` value, and SHALL send no GitHub request for a stop that it does not clear.

#### Scenario: A stop outside the merged rule
- **WHEN** a test runs `clear_stops` on a fake store with a stop at another step and a merged plan
- **THEN** the fake store records no fresh item read and no request for the `merged` rule

### Requirement: Stops spec and workflow document name the merged rule
The stops specification and `docs/ROADMAP_WORKFLOW.md` SHALL name the clear rule `merged` and MUST remove the statement that a plan merge writes no Status for a Blocked item.

#### Scenario: The workflow document and stops specification name the rule
- **WHEN** a check reads `docs/ROADMAP_WORKFLOW.md` and `openspec/specs/roadmap-implement-job/stops/spec.md`
- **THEN** both name the clear rule `merged`, and the workflow document holds no statement that a plan merge writes no Status for a Blocked item

### Requirement: A stop of a plan draft is a stage result
When the watch row stops an item whose pull request is its plan and not its delivery, the `stopped` result line SHALL be for `stage` with `row=watch` and the pull request in `pull`, and the grade report SHALL count one stopped stage attempt for that plan. A stop of a delivery draft SHALL stay an `implement` result, also when the delivery uses the plan branch.

#### Scenario: A plan draft stop after its review fix rounds
- **WHEN** the reviews of an open plan draft use up their fix rounds and the watch row stops its item
- **THEN** the round logs one `job=stage` `result=stopped` line with `row=watch` and the plan pull request, writes no `job=implement` line for the item, and keeps the stop comment, Status Blocked and `implement.result` stopped

#### Scenario: A delivery stop on the plan branch
- **WHEN** a delivery draft whose `implement.pr` names its pull request uses the plan branch and the watch row stops its item
- **THEN** the round logs one `job=implement` `result=stopped` line with `step=pull_request` and `error=none` and no `job=stage` line

### Requirement: A retry removes the cancel try of a cancelled check
`implement: retry` SHALL clear `implement.cancel_try` with `implement.stopped`, so that a person's retry gives the item its one cancel try again. A continuation of the Service and a clear at the merge of the plan SHALL keep `implement.cancel_try`.

#### Scenario: A retry clears the cancel try
- **WHEN** a trusted person comments `implement: retry` on an item whose record holds `implement.stopped` and `implement.cancel_try`
- **THEN** the job record holds neither `implement.stopped` nor `implement.cancel_try`

#### Scenario: A continuation keeps the cancel try
- **WHEN** the Service clears a stop of the kind `job` by the rule `continue`, and the record of the item holds `implement.cancel_try`
- **THEN** the job record keeps `implement.cancel_try`

#### Scenario: A clear at a merged plan keeps the cancel try
- **WHEN** the Service clears a stop at the plan pull request of an item because its plan merged, and the record holds `implement.cancel_try`
- **THEN** the job record keeps `implement.cancel_try`
