# roadmap-fix-checks Specification

## Purpose
How the roadmap step `fix-checks` repairs failed checks on pull requests: bounds enforcement, tier 1 deterministic repair with zero model calls, tier 2 model repair, plan scope confinement, and runner Job integration.

## Requirements

### Requirement: The step admits only bot pull requests and enforces bounds
The step `fix-checks` SHALL judge only open bot pull requests. It SHALL stop on an `owner/*` label of the pull request or the item, but not on the Service's own `owner/service`. When an expected head is given, the step SHALL skip when the remote head differs. It SHALL enforce a soft cap of `roadmap.fix_checks.soft_cap_rounds` rounds (3 by default, more while the errors fall), a hard cap of 5 rounds, and at most 3 heads with a failed check per pull request.

#### Scenario: A pull request with an owner label stops
- **WHEN** `fix-checks` runs on a pull request with an `owner/human` or `owner/agent` label
- **THEN** the step stops and makes no changes

#### Scenario: The claim of the Service does not stop the step
- **WHEN** `fix-checks` runs on a pull request and an item that hold `owner/service`
- **THEN** the step judges the failed check

#### Scenario: A moved head returns skipped
- **WHEN** the head of the pull request differs from the expected head
- **THEN** the step returns skipped

#### Scenario: Caps enforce round limits
- **WHEN** a pull request reaches 5 rounds or reaches the soft cap without error reduction
- **THEN** the step halts further attempts

#### Scenario: Head cap stops after 3 heads
- **WHEN** a pull request already has 3 distinct heads recorded and a new head arrives with a failed check
- **THEN** the step halts further attempts

#### Scenario: A draft whose checks pass after the third repair is marked ready
- **WHEN** the step runs with `--confirm` on the head that its third repair pushed, every check passes, and `draft_readiness` answers ready
- **THEN** the step marks the draft ready and returns `ready`

### Requirement: The dry run makes zero requests
`devops roadmap step fix-checks --dry-run` SHALL make zero requests and mutate no state.

#### Scenario: Dry run
- **WHEN** `devops roadmap step fix-checks --pull 42 --dry-run` runs
- **THEN** the command exits 0 and makes zero requests

### Requirement: The step writes nothing without --confirm
Without `--confirm`, the step SHALL return `planned` with the action that it would take. It SHALL post no comment, write no mark, make no checkout, run no fixer and push nothing.

#### Scenario: A run without --confirm writes nothing
- **WHEN** the step runs without `--confirm` on a bot pull request with a failed check
- **THEN** the step returns `planned`, and GitHub, the store and the branch are unchanged

### Requirement: The step leaves an item to its live implement Job
When the record of the item names an implement Job with no recorded state (`implement.job` set and `implement.job_state` empty), the step SHALL return `skipped` with no checkout, no comment and no mark. A Job with a recorded state has ended and SHALL NOT stop the step.

#### Scenario: An item that a live implement Job holds is skipped
- **WHEN** the step runs with `--confirm` on a bot pull request whose item records `implement.job` and no `implement.job_state`
- **THEN** the step returns `skipped` with a reason that names the Job, and makes no checkout, no comment and no mark

#### Scenario: An item whose implement Job ended is judged
- **WHEN** the step runs on a bot pull request whose item records `implement.job` and `implement.job_state`
- **THEN** the step judges the failed check

### Requirement: The step does not repeat a round that ended with no repair
When `fix_checks.key` equals `<head>:<check>` of the check of the round (the check that `--check` names, else the first failed check) and `fix_checks.result` is `failed`, `stopped` or `wait`, the step SHALL return `skipped` before it reads the log, with no model request, no comment and no new mark. A new head or another failed check SHALL start a round.

#### Scenario: The same head and check get no second round
- **WHEN** the step runs with `--confirm` on a head and check whose last round ended `failed`, `stopped` or `wait`
- **THEN** the step returns `skipped`, makes no checkout and no model request, posts no comment, and leaves the record as it is

#### Scenario: A new head or a new failed check starts a round
- **WHEN** the record holds a failed round of another head, or of another check on the same head
- **THEN** the step runs the round on the head and check of now

### Requirement: One launcher seam builds the Job of a row
The Service SHALL build the implement and the fix-checks Jobs from the suspended CronJob `devops-cli-runner` through one seam that takes the args, the size, the name, the deadline and the labels of the row. Only the implement Job SHALL carry the label `implement-repo`, and a Job of another row SHALL send its telemetry as `roadmap-<row>`.

#### Scenario: The admission policy admits a fix Job
- **WHEN** the seam builds the fix-checks Job of pull request 7 of `example/project` with or without `--confirm`, suspended or not
- **THEN** the Job has the runner image, the args only, 4 CPU with 9Gi as request and limit, the component `roadmap-fix-checks`, no `implement-repo` label

#### Scenario: A running fix Job holds no implement lock
- **WHEN** a fix-checks Job runs and a new implement unit is due with a free place
- **THEN** the implement row creates the implement Job

### Requirement: The watch row starts one fix-checks Job for a due unit
In mode `plan` or `on` of `roadmap.fix_checks.mode`, the watch row SHALL re-read the pull request head and create one Job for each due unit whose head still matches, named `RepoRef.unit_name(fix-checks, "<pr>:<head>:<check>", item)`, that runs `devops roadmap step fix-checks` with `--repo`, `--pull`, `--head` and `--check`, and with `--confirm` only in mode `on`. A second create of the name SHALL get 409. Mode `off` SHALL send no request.

#### Scenario: Plan mode starts a Job and writes nothing to GitHub
- **WHEN** the watch row finds a finished bot delivery pull request with a failed `Tests & Coverage` check in mode `plan`
- **THEN** the cluster holds one fix-checks Job with no `--confirm`, and the row sends GitHub only read requests (GraphQL poll and pull request head read)

#### Scenario: A second create of the same unit gets 409
- **WHEN** the seam creates the Job of the same head and check twice
- **THEN** the second create raises the 409 error and the cluster holds one Job

#### Scenario: Mode on runs the step with confirm
- **WHEN** the mode is `on` and a unit is due
- **THEN** the args of the Job end with `--confirm`

### Requirement: A fix Job goes first under the shared model limit
The implement, stage and fix-checks Jobs SHALL run at most `roadmap.model_jobs` at once (default 2), for every repository together. A fix Job with no free place SHALL be created suspended, and the watch row SHALL resume it first. A waiting fix Job SHALL hold its place against a new implement or stage Job only while the mode is not `off`, its repository is in `service.repos`, and it waited at most `roadmap.fix_checks.max_wait_minutes`.

#### Scenario: A waiting fix Job holds the place of a new implement Job
- **WHEN** `roadmap.model_jobs` is 1, a fix Job waits suspended, and an implement unit is due
- **THEN** the implement row creates no Job and waits

#### Scenario: A waiting fix Job holds the place of a new stage Job
- **WHEN** `roadmap.model_jobs` is 1, a fix Job waits suspended, and a Ready item is due for stage
- **THEN** the stage row creates no Job

#### Scenario: The watch row resumes the waiting fix Job
- **WHEN** a model Job ends while a fix Job of the repository waits suspended
- **THEN** the next round of the watch row resumes the fix Job and creates no other Job for its unit

#### Scenario: A waiting fix Job of a repository outside service.repos holds no place
- **WHEN** `service.repos` holds `example/project` and a fix Job of `example/other` waits suspended
- **THEN** `model_slots` counts no waiting Job, and a fix Job of `example/project` counts one

### Requirement: The limits of a fix Job nest under the cap
The deadline of a fix Job SHALL be `roadmap.implement.step_time_limit_seconds` plus 1800 s, and `prepare_round` SHALL write `ends` so the agent phase enforces that limit across turns, hook install, and hook runs with class `timeout`. The Service SHALL refuse to build the Job when the order request < command < step < deadline <= 14400 s breaks, or when the deadline is less than 300 s above the step.

#### Scenario: The defaults and the cluster values nest
- **WHEN** the deadline is computed from the code defaults or from the values of `k8s/devops/configmap.yaml`
- **THEN** request < command < step < deadline <= 14400, and the deadline is at least 300 s above the step

#### Scenario: A deadline above the cap is refused
- **WHEN** the step limit gives a deadline above 14400 s, or the command limit is not below the step limit
- **THEN** the Service raises a configuration error that names the setting

#### Scenario: Fix-checks agent stops at its step end time
- **WHEN** a fix-checks agent phase runs past `ends` before hook install, during a hook command, or during a model turn
- **THEN** it stops with class `timeout` and writes result `failed`

### Requirement: The watch row reports each ended fix Job once
The watch row SHALL read the result line of each ended fix Job once, count it in `devops_cli_service_fix_checks_jobs_total`, and write it in the Job annotation `roadmap.devops-cli/outcome`. It SHALL log it as the result line of the job `fix_checks`, but not for a dry run. A Job with no result line SHALL have the outcome `deadline` when its deadline ended it, `error` when its command exited 1, and else `none`. The alert `RoadmapFixChecksJobWithoutResult` SHALL fire for each of the three.

#### Scenario: An ended Job is reported once
- **WHEN** a fix Job ends with the result line `stopped` and the watch row runs twice
- **THEN** the first round logs and counts `stopped` and writes the annotation, and the second round reports nothing

#### Scenario: A dry run writes no result line and is counted
- **WHEN** a fix Job of mode `plan` ends with the result line `planned` and the watch row runs twice
- **THEN** the first round writes no `roadmap job result:` line, adds 1 to `devops_cli_service_fix_checks_jobs_total` with `result="planned"` and writes the annotation `planned`, and the second round reports nothing

#### Scenario: A Job with no result line fires the alert
- **WHEN** the counter of the result `none`, `error` or `deadline` grows in the last hour
- **THEN** `RoadmapFixChecksJobWithoutResult` fires for the repository

#### Scenario: A Job that its deadline ended is deadline
- **WHEN** a fix Job ends with the condition reason `DeadlineExceeded` and no result line
- **THEN** the round reports and counts the outcome `deadline`

### Requirement: A lost fix round gets the next attempt
When the last attempt of a unit is a lost round, the watch row SHALL create the next attempt, named from `<pr>:<head>:<check>#<n>`, after a wait of 30 minutes doubled at each attempt up to 2 hours, and at most `roadmap.implement.continuations_per_item` attempts after the first. Each other round SHALL end its unit. In mode `plan`, only a Job with no result line gets the next attempt, because only the unit record holds the class.

#### Scenario: The next attempt waits
- **WHEN** a fix Job ended with no result line and the failure class `ci_infra`
- **THEN** no Job is created before 30 minutes, and attempt 2 is created after them

#### Scenario: The attempts stop at the cap
- **WHEN** `roadmap.implement.continuations_per_item` is 1 and each attempt ends with no result line and the failure class `ci_infra`
- **THEN** the unit has 2 Jobs and no third

#### Scenario: A result line ends the unit
- **WHEN** the Job of a unit ended with a result line of a round that is not lost, such as `failed` with the class `limit_reached` or with no class
- **THEN** the watch row creates no other Job for that head and check

#### Scenario: A Job that its deadline ended gets no next attempt
- **WHEN** the Job of a unit has the outcome `deadline`, and the watch row runs a day later
- **THEN** the watch row creates no other Job for that head and check

#### Scenario: The model gateway ended the round
- **WHEN** the Job of a unit ended with the result `failed` and the class `provider`
- **THEN** the watch row logs and counts the attempt as `failed`, and it creates attempt 2 after 30 minutes

#### Scenario: A unit that ended for its memory gets no next attempt
- **WHEN** the Job of a unit ended with the outcome `none` and the class `oom`
- **THEN** the watch row records the class `oom` and creates no other Job for that head and check

### Requirement: The step repairs the check that its caller names
With `--check`, the step SHALL take that failed check of the head, and SHALL return `skipped` when the check does not fail on the head. With no `--check` it SHALL take the first failed check.

#### Scenario: The named check is the check of the round
- **WHEN** two checks fail and the step runs with `--check` on the second
- **THEN** the planned action names the second check

#### Scenario: A named check that does not fail is skipped
- **WHEN** the step runs with `--check` on a check that does not fail on the head
- **THEN** the step returns `skipped`

### Requirement: A push that the lease refuses after a move of the head is a skip
When the push of a repair fails and the head of the pull request moved after the judgment, the step SHALL return `skipped` and write no mark. A refused push on a head that did not move SHALL stay an error.

#### Scenario: A moved head refuses the push
- **WHEN** another writer moves the head after the judgment and the lease refuses the push
- **THEN** the step returns `skipped` and the `fix_checks.*` marks stay unset

#### Scenario: A refusal on an unmoved head raises
- **WHEN** the push fails and the head did not move
- **THEN** the step raises the git error

### Requirement: A kill of the step exits 75
When SIGTERM ends `devops roadmap step fix-checks` while the step runs, the command SHALL exit 75 and write no result line.

#### Scenario: SIGTERM during the step
- **WHEN** an eviction sends SIGTERM to the pod while the step runs
- **THEN** the command exits 75 with no result line

### Requirement: The cluster template lets six model Jobs run
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `roadmap.model_jobs` to 6, the owner choice for all repositories together. The code default of the setting SHALL stay 2.

#### Scenario: The rendered template and the code default
- **WHEN** the settings model reads the `roadmap` section of the template, and when no value sets `roadmap.model_jobs`
- **THEN** the template gives 6, and the code default is 2

### Requirement: The item record keeps the attempts of a fix unit
In mode `on`, the watch row SHALL write the attempt, the outcome, the failure class and the next allowed time of each fix Job that it reports in the item record `fix_checks.units`, keyed by `<pr>:<head>:<check>`, and a unit with no Job SHALL take its last attempt from that record, so the TTL of a Job resets nothing. Mode `plan` SHALL write no record.

#### Scenario: The attempt after the TTL is the next attempt
- **WHEN** in mode `on` attempt 1 of a unit ended with no result line, the TTL deleted it, and the unit is due a day later
- **THEN** the watch row creates attempt 2

#### Scenario: An error in the record ends the unit after the TTL
- **WHEN** in mode `on` the Job of a unit ended with the outcome `error` and the TTL deleted it
- **THEN** the watch row creates no Job for that unit

#### Scenario: Mode plan writes no unit record
- **WHEN** in mode `plan` the watch row reports an ended fix Job
- **THEN** the item record holds no `fix_checks.units`

#### Scenario: A record of an earlier release
- **WHEN** a unit record holds the attempt, the outcome `failed` and the next allowed time, and no class or a text that names no class
- **THEN** the watch row reads the record with no class, and the unit stays ended

### Requirement: One pull request has at most one live fix Job
The watch row SHALL create no Job for a unit of a pull request while a fix Job of that pull request runs or waits suspended. A unit of another check or another head of that pull request SHALL get its Job after that Job ends.

#### Scenario: A second failed check waits for the live Job
- **WHEN** the fix Job of the lint check of a head runs and a test shard of the same head fails
- **THEN** the round creates no Job, and it creates the Job of the shard after the lint Job ends with no repair

#### Scenario: A new head is a new unit
- **WHEN** the fix Job of the old head ended and the new head of the pull request fails a check
- **THEN** the round creates one Job for the new head

### Requirement: The watch row deletes a fix Job that waited too long
The watch row of any repository SHALL delete a fix Job that waited suspended longer than `roadmap.fix_checks.max_wait_minutes` (default 360), also a Job of a repository outside `service.repos`, and SHALL write a log line that names it. The policy `roadmap-service-job-deletes` SHALL admit the delete of a suspended fix-checks Job by the Service, and SHALL refuse the delete of a runner Job that runs.

#### Scenario: A fix Job past the wait limit is deleted
- **WHEN** a fix Job of `example/other` waited suspended one second longer than the limit, and the round of `example/project` runs
- **THEN** the round deletes it, logs one line that names it, and counts `expired`

#### Scenario: A fix Job within the wait limit stays
- **WHEN** a fix Job waited suspended exactly the limit
- **THEN** the round deletes nothing

#### Scenario: The policy admits only the delete of a waiting fix Job
- **WHEN** the Service deletes a stage Job, a suspended fix-checks Job, a fix-checks Job that runs, and a runner Job
- **THEN** the policy admits the first two and refuses the last two

### Requirement: The ready path of the step needs no repair
With `ready_only`, the step `fix-checks` SHALL run only its ready path: a head with a failed check SHALL give `skipped`, with no repair, no comment, no ready mark and no record.

#### Scenario: A check that fails after the read of the watch row
- **WHEN** the step runs with `ready_only` and `--confirm` on a repaired draft whose head has a failed check, of the class lint or `ci_infra`
- **THEN** the step gives `skipped`, posts no comment and marks nothing ready

### Requirement: The fix-checks panel draws 3 series and Other
The panel `Service Fix-Checks Jobs by Result` SHALL draw one series for each of Started (created, resumed), Repaired (repaired, ready) and No result line (none, error, deadline), and one series Other for each other result, each with a fixed legend.

#### Scenario: The panel has 4 fixed series
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the panel has the targets Started, Repaired, No result line and Other, and no legend that names a label

### Requirement: The Job makes its process unreadable before the repair
With `--confirm` in a runner Job, each phase of `devops roadmap step fix-checks` SHALL clear the dumpable flag of its own process first, before the runner check and before it reads a file of the run. A kernel that refuses the call SHALL stop the command before the step.

#### Scenario: A confirmed round hardens its process first
- **WHEN** the command runs with `--confirm` in a runner Job, with each value of `--phase`
- **THEN** it calls `deny_environment_reads`, then the runner check, or the check of the agent phase for `--phase agent`, and only then the phase

### Requirement: The step marks an implement draft ready only by the readiness rule
When the step finds an implement draft that it repaired (`fix_checks.result` equal to `repaired` or `rebased`), or whose implement Job ended at the draft (`implement.result` equal to `drafted`), whose item holds no stop, with every check passing on the head, it SHALL ask `draft_readiness`. It SHALL mark the draft ready with the expected head only when the answer is ready, and SHALL return `ready`. Otherwise it SHALL leave the draft as it is.

#### Scenario: A repaired draft whose checks pass is marked ready
- **WHEN** the step runs with `--confirm` on a repaired implement draft whose checks pass and that `draft_readiness` calls ready
- **THEN** the step marks the draft ready with the expected head and returns `ready`

#### Scenario: A drafted implement draft whose checks pass is marked ready
- **WHEN** the step runs with `--confirm` and `ready_only` on an implement draft whose item records `implement.result` equal to `drafted`, whose checks pass and that `draft_readiness` calls ready
- **THEN** the step marks the draft ready with the expected head and returns `ready`

### Requirement: The repair runs as the phases prepare, agent and publish
With `--confirm`, `devops roadmap step fix-checks` SHALL take `--phase prepare|agent|publish` and `--work` (#8540). In a runner, `--confirm` with no `--phase` or with `--phase all` SHALL exit 2 with a parser usage error. `prepare` SHALL judge the round and clone with git and GitHub calls only, and leave no credential in `work/`. The agent phase SHALL make no GitHub call. `publish` SHALL check the claim, publish the patch, and write the record and the comment of the round.

#### Scenario: The three phases on a run folder
- **WHEN** `prepare`, `agent` and `publish` run one after the other on one run folder for a failed check
- **THEN** the agent phase sends no request, and `publish` returns `repaired` with the new head and records the repair

#### Scenario: A round that prepare ends
- **WHEN** the item holds an owner label
- **THEN** `prepare` gives the report `stopped` and writes no inputs, the agent phase writes nothing, and `publish` gives no second report

#### Scenario: A wait or a ready mark that prepare ends
- **WHEN** `prepare` waits on a CI infrastructure failure, or marks a green draft ready, in separate phases
- **THEN** `prepare` gives the report `wait` or `ready`, and `publish` gives no second report, posts no second comment and marks nothing again

#### Scenario: A state that says ended while a step is due
- **WHEN** the state file says that the round ended, and the round has a repair or a ready mark due
- **THEN** `publish` raises `PhaseOutputError` and pushes nothing

#### Scenario: Prepare on a hostile branch
- **WHEN** `prepare` runs on a head branch with a build hook
- **THEN** it starts only git, and gh for the log of the failed run, and its clone holds no token, no credential helper and no extra header

#### Scenario: The workflow files of the plan
- **WHEN** the merged `tasks.md` of the item names `.github/workflows/ci.yml` by the rule of "Workflow files of a plan follow the Changes line"
- **THEN** `publish` reads that file from the merged plan on the default branch, and lets the patch change it and no other workflow file

#### Scenario: A phase of a repair with no run folder
- **WHEN** the command runs `--phase agent` or `--phase publish` with `--confirm` and no `--work`
- **THEN** the command exits 1

### Requirement: A plan Job on the phases plans in prepare only
Without `--confirm`, `--phase prepare` SHALL run the plan round and print its result line, and `--phase agent` and `--phase publish` SHALL exit 0 with nothing to do, so a Job in mode `plan` on the phases runs (#6690).

#### Scenario: A plan Job on the phases
- **WHEN** each container of a Job in mode `plan`, built from a template on the phases, runs its args
- **THEN** each exits 0, and only `prepare` runs the plan round and prints the result `planned`

### Requirement: Publish checks the claim before the push
`publish` SHALL run `check_preconditions` on the pull request and the item as GitHub holds them at its start and again right before the push. A round that the check stops SHALL push nothing and write no record.

#### Scenario: A claim after the agent phase
- **WHEN** an owner label appears on the pull request after the agent phase, before `publish` starts or before its push
- **THEN** `publish` returns `stopped` with the reason, pushes nothing and writes no record

### Requirement: Publish builds the target of its push from GitHub
`publish` SHALL check the state of `prepare` against the live pull request: the repository, the pull request, the head branch, the item and the judged head. It SHALL push to the live head branch of the repository on GitHub with a lease on the judged head, as the bot, with the workflow files that it reads from the merged plan. The state file SHALL name no URL. `publish` SHALL take the check from the failed checks of the judged head.

#### Scenario: A state file with another branch between separate phases
- **WHEN** the state file names a head branch other than the head branch of the pull request
- **THEN** `publish` returns `stopped` and pushes nothing

#### Scenario: A fixer that rewrites the origin of the clone
- **WHEN** an agent sets `remote.origin.url` of the clone to another repository
- **THEN** `publish` fetches from and pushes to the repository on GitHub, and no git call names the other repository

#### Scenario: A clone with another origin
- **WHEN** `prepare` makes its clone
- **THEN** it clones the repository on GitHub into the run folder, and the step reads the origin of no other clone

#### Scenario: A separate publish with another origin
- **WHEN** the state file names a URL
- **THEN** `publish` raises `PhaseOutputError` and pushes nothing

#### Scenario: A check that the state file forges
- **WHEN** the state file names a check that is no failed check of the judged head
- **THEN** `publish` returns `skipped` and pushes nothing

#### Scenario: A hostile name of a check
- **WHEN** the failed check has a name with a newline, a handle and a link
- **THEN** the commit message holds the name on one line, and the comment shows the handle and the link in code spans

#### Scenario: A state file that is not the state of prepare
- **WHEN** the state file is a link to `/proc/self/environ`, holds a key outside its model or text that is not JSON, or names another pull request
- **THEN** `publish` raises `PhaseOutputError`, pushes nothing, and its message holds no text of the file

### Requirement: The agent phase holds no App key
With `--confirm`, `--phase agent` SHALL run only when `roadmap.implement.in_runner` is true and the environment holds no App private key, `GH_TOKEN` or `GITHUB_TOKEN`. It SHALL not ask for the runner check of the App.

#### Scenario: The agent phase with an App key
- **WHEN** `--phase agent` starts with the App private key or a GitHub token in its environment
- **THEN** it raises an error that names the variable and runs no step

### Requirement: Publish takes only the enums of the outcome
`publish` SHALL take the result of `outcome.json` from the enum of the step only: `repaired` or `rebased` with a patch, and `failed` or `stopped` with none. Each other outcome SHALL raise `PhaseOutputError` and push nothing. The reason of the agent SHALL reach the report masked and on one line.

#### Scenario: An outcome outside the enums
- **WHEN** `outcome.json` names the result `ready`, or holds a key outside the model
- **THEN** `publish` raises `PhaseOutputError` and pushes nothing

### Requirement: Fix-checks result line carries repair tokens
The agent phase SHALL record `tokens` in `AgentOutcome.counts`, `FixChecksReport.to_json` SHALL include `tokens` when set and omit it when `None`, and `fix_checks_row._report` SHALL log `tokens=<n>` on the `roadmap job result:` line when present so `devops roadmap eval grades` reports efficiency for `fix_checks`.

#### Scenario: Model repair logs tokens through phases, report, and grades
- **WHEN** a run ends with 123 tokens
- **THEN** `FixChecksReport.to_json()` contains `"tokens": 123` and the result line holds `tokens=123`

### Requirement: Fix-checks item comments
The fix-checks agent phase SHALL receive the trusted comments of the item in `#6167` `SectionForm` within `CONST_ROADMAP_IMPLEMENT_COMMENTS_MAX_TOKENS`, carried across `prepare` and `agent` phases in `AgentInput.comments`, so an earlier failure reason reaches the agent with no GitHub call during the agent phase.

#### Scenario: Failure reason from an earlier attempt reaches fix-checks
- **WHEN** the fix-checks step builds `AgentInput` for an item with a trusted failure reason comment
- **THEN** `prepare` writes the `# Comments on the item` section into `AgentInput.comments` and the agent task includes that comment text

### Requirement: Repair step skips a moved head
When `open_checkout` clones a head branch whose remote tip exists and differs from the judged `status.head_sha`, the repair step SHALL return `skipped` with reason `Head has moved` and exit 0 without raising `RoadmapImplementError`.

#### Scenario: Worktree tip differs from the judged head
- **WHEN** the remote head branch tip in the repair checkout is not `status.head_sha`
- **THEN** the step returns `skipped` with reason `Head has moved`, raises no `RoadmapImplementError`, pushes nothing, and exits 0

### Requirement: Moved-head skip writes no result line and is counted
The fix-checks result writer SHALL emit no `roadmap job result:` line when a Job ends with `skipped` and a reason starting with `Head has moved`, while still annotating the Job, recording the unit, and adding one to `devops_cli_service_fix_checks_jobs_total` with `result="skipped"`.

#### Scenario: Skip emits no result line and increments counter
- **WHEN** `fix_checks_row` reports an ended Job whose log holds `result="skipped"` and `reason="Head has moved"`
- **THEN** it emits no `roadmap job result:` line and increments `devops_cli_service_fix_checks_jobs_total{result="skipped"}` by 1

### Requirement: Watch row re-reads the pull request head
The fix-checks watch row SHALL read the current head of the pull request before creating a fix-checks Job and create no Job when the head moved or the pull request is not open.

#### Scenario: Head moved before the Job start
- **WHEN** the watch row holds a verdict at head A and the pull request head is now B
- **THEN** the row creates no fix-checks Job for the unit at head A

### Requirement: A CI infrastructure failure posts a comment and waits
When the failure is classified as `ci_infra`, the step SHALL post one comment explaining the infrastructure failure and return status `wait`.

#### Scenario: A CI infrastructure failure waits
- **WHEN** a check fails due to CI infrastructure issues
- **THEN** the step posts a comment, records result wait, and stops

### Requirement: The command repairs a failed check with one agent run
With `--confirm`, `devops roadmap step fix-checks` SHALL refuse to run outside a runner Job. In a runner Job it SHALL clone the head branch, rebase onto main and run one agent on the model of `ai.tasks.fix_checks` with the failed check. The fix SHALL be one commit of the bot on the judged head, or, for a rebased branch, one commit on main with the work of the branch and the fix. `publish` SHALL push with a lease on the judged head and return `repaired`.

#### Scenario: A failed check ends repaired
- **WHEN** the command runs with `--confirm` on a bot pull request with a failed check, and the agent commits a change
- **THEN** the step returns `repaired`, and the head branch on `origin` has one new commit

#### Scenario: The command refuses to repair outside a runner Job
- **WHEN** the command runs with `--confirm` in a process that is not a runner Job
- **THEN** the command exits 1 and reads no pull request

#### Scenario: A push whose lease breaks is refused
- **WHEN** another writer moves the head branch on `origin` after the judgment and before the push
- **THEN** the push fails, the commit of the other writer stays, and the step records no repair

#### Scenario: The checkout refuses a missing head branch or another judged head
- **WHEN** `origin` holds no head branch of the pull request, or `open_checkout` is called with a judged head other than the branch tip
- **THEN** `open_checkout` raises `RoadmapImplementError` before any agent runs (and `prepare_round` skips a moved remote tip via `Repair step skips a moved head`)

#### Scenario: A branch behind main
- **WHEN** main gets a new commit after the branch point, and the agent commits a change
- **THEN** the step returns `repaired`, and one commit follows the tip of main

#### Scenario: A branch behind main with no fix
- **WHEN** the agent of a rebased branch adds no commit
- **THEN** the step returns `rebased`, and the new head holds the tip of main

#### Scenario: A rebase conflict that no rule settles
- **WHEN** main changes a source file that the branch also changes
- **THEN** the step returns `stopped` with a reason that names the file, sends no model request and pushes nothing

#### Scenario: A lease that moved after a rebase
- **WHEN** another writer moves the head branch after the rebase and before the push, and GitHub then gives the moved head
- **THEN** the step returns `skipped` with the reason `Head has moved: the lease refused the push`

### Requirement: The comment of a pushed repair names its files
After the push of a repair, the step SHALL upsert its marked comment for the check. The comment SHALL name the warnings about the repository and each file of the repair, masked and in a fenced block. The commit of a rebased branch holds all its work, so its comment SHALL name no file.

#### Scenario: The files of a repair
- **WHEN** the step pushes a repair that changes `src/sample.py`
- **THEN** the comment of the step names the file

### Requirement: The cluster ConfigMap names the soft cap setting
The comment of `roadmap.fix_checks` in `k8s/devops/configmap.yaml` SHALL name `roadmap.fix_checks.soft_cap_rounds`, its default of 3 and its hard cap of 5, and the file SHALL set no value for it.

#### Scenario: The ConfigMap renders with the comment
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs, and `git grep -n -F 'roadmap.fix_checks.soft_cap_rounds' -- k8s/devops/configmap.yaml` runs
- **THEN** the hook exits 0 with `kubeconform (rendered product base k8s/devops)` passed, and the grep prints one line, the comment of the block `fix_checks`

### Requirement: The step repairs the findings of the reviews
With the check `roadmap review` on a green head whose reviews ask for a fix, the step SHALL give the agent the newest review of each reviewer that the session login posted on that head, and push the repair as for a failed check. The caps of rounds and heads of the failed checks SHALL not stop this round, and neither the round nor its head SHALL count for them. The step SHALL give the agent no review of another login and no review of another head.

#### Scenario: The agent gets the findings
- **WHEN** a green head has a review of the session login, a review of another login with the same marker, and a review of an earlier head
- **THEN** the task of the agent holds the text of the first review only, and the step pushes one commit

#### Scenario: A repair that changes nothing
- **WHEN** the agent adds no commit for the findings
- **THEN** the step returns `failed`, pushes nothing, and the fix unit of the head is ended

### Requirement: The ready path of the step waits for the reviews
In mode `on` of `roadmap.review.mode`, the step SHALL mark no draft ready whose head has not passed its reviews.

#### Scenario: Green checks and no review
- **WHEN** a repaired draft has green checks and no review judged its head
- **THEN** the step returns `skipped` and sends no ready mark

### Requirement: One rule says that a fix round is lost
A fix round is lost when its result line says `failed` with a class whose action in `ACTION_BY_CLASS` is `retry`, or when its Job has the outcome `none` with no failure class or with a class whose action is `retry`. An outcome `none` with a class whose action is another action, such as `oom` with `raise_limit`, SHALL end its unit. The watch row and the step SHALL read this one rule.

#### Scenario: A class with the action retry
- **WHEN** the result of a round is `failed` with the class `provider`, `timeout` or `ci_infra`
- **THEN** the round is lost

#### Scenario: A round that judged the work
- **WHEN** the result of a round is `failed` with no class, with `limit_reached` or with `test`
- **THEN** the round is not lost

#### Scenario: Another outcome with a class that has the action retry
- **WHEN** a Job has the outcome `deadline` with the class `timeout`, `wait` with the class `ci_infra`, or `skipped` with the class `head_moved`
- **THEN** the round is not lost

#### Scenario: A no-result round with the class oom
- **WHEN** a Job has the outcome `none` and the class `oom`
- **THEN** the round is not lost, and its unit gets no next attempt

#### Scenario: A no-result round with a retry class
- **WHEN** a Job has the outcome `none` and the class `ci_infra` or `network`
- **THEN** the round is lost, and its unit gets its next attempt

#### Scenario: A no-result round with no class
- **WHEN** a Job has the outcome `none` and no failure class
- **THEN** the round is lost

### Requirement: The step records the end of a round that is not lost
For a round that ended with no repair, the step SHALL write `fix_checks.key`, `fix_checks.result` and the failure class in `fix_checks.failure`. For a lost round it SHALL write none of the three, so the next attempt runs on the same head and check.

#### Scenario: The model gateway ended the round
- **WHEN** the agent phase of a round ends `failed` with the class `provider`, and the step runs again on the same head and check
- **THEN** the first run returns `failed` with the class `provider` and writes none of the three keys, and the second run makes a round

#### Scenario: The agent used its limit
- **WHEN** the agent phase of a round ends `failed` with the class `limit_reached`
- **THEN** the step records `fix_checks.result` as `failed` and `fix_checks.failure` as `limit_reached`, and the next run on that head and check returns `skipped`

### Requirement: A fix round of a plan draft gets a task that keeps to the plan
When the pull request holds only a plan (`DraftKind.STAGE_PLAN`), the task of the fix-checks agent
SHALL state that the pull request holds only a plan, that the agent changes only the files of the
change folder, and that it implements nothing, ticks no task and archives nothing. The task SHALL
carry the log of the failed check or the text of the reviews as data, as the other two tasks do.

#### Scenario: The task of a plan draft
- **WHEN** the round prepares the inputs of a pull request that the item's `stage.pr` names, with the title of a plan draft
- **THEN** the task of the agent states that the pull request holds only a plan and that the agent implements nothing, ticks no task and archives nothing, and it carries the comments that the pull request gave

#### Scenario: The task of a delivery draft
- **WHEN** the round prepares the inputs of a delivery draft, and the failed check is the review check or another check
- **THEN** the task of the agent is the text `agent_task_review` or `agent_task_check` of its check, with the item, the repository, the default branch and the log

### Requirement: Publish of a plan draft refuses a file outside the plan
`publish` of a fix round of a plan draft SHALL refuse a branch that, with the patch, changes a file
outside the change folder of the plan against the default branch, SHALL push nothing, and SHALL
name the file in the reason of the report. The report SHALL be `stopped`.

#### Scenario: A plan draft patch that changes code
- **WHEN** the agent of a plan draft commits a change of `src/devops_cli/shout.py`, a file outside the change folder
- **THEN** `publish` returns `stopped` with a reason that holds `src/devops_cli/shout.py`, the head branch of the origin holds no new commit, and the record names the result `stopped`

#### Scenario: A plan draft round that removes a file outside the plan
- **WHEN** the agent of a plan draft commits the deletion of a file outside the change folder
- **THEN** `publish` returns `repaired`, and the new head of the branch holds no such file

#### Scenario: A plan draft whose clone holds no change folder
- **WHEN** the clone of `prepare` holds no `openspec/changes/<item>-*` folder, and the agent of the plan draft commits a change of any file
- **THEN** `publish` returns `stopped` with a reason that holds that path, and pushes nothing

### Requirement: Publish of a plan draft accepts the files of the plan
`publish` of a fix round of a plan draft SHALL accept a patch that changes only `.openspec.yaml`,
`proposal.md`, `design.md`, `tasks.md` or a spec delta of the change folder, and SHALL push the
commit of the bot.

#### Scenario: A plan draft patch of its change folder
- **WHEN** the agent of a plan draft commits a change of `openspec/changes/<item>-<slug>/proposal.md` only
- **THEN** `publish` returns `repaired`, and the head branch of the origin holds one new commit of the bot

### Requirement: The stage publish and the fix round refuse the same plan paths
The stage `publish` of a plan SHALL refuse exactly the paths that the `publish` of a fix round of a
plan draft refuses, and both SHALL give the reason `stage_publish_path_refused` with the path.

#### Scenario: The same outside and plan paths at both publishes
- **WHEN** the same outside path and the same plan file are given to the plan-path rule of the stage
  `publish` and to the `publish` of a fix round of a plan draft
- **THEN** both refuse the outside path with the reason that names it, and both accept the plan file
