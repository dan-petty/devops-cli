# roadmap-implement-job/runner-job Specification

## Purpose
The runner Job of an implement item: how the Service submits it, the arguments and the token that it gets, its size and resources, its isolation, the start from a workstation, and how a round reports a Job that ended.

## Requirements

### Requirement: The job runs steps only in a runner
The job SHALL run a step only when the setting `roadmap.implement.in_runner` is true. With it false, `--confirm` SHALL run no step. It SHALL start a runner Job for the Item that `--item` names (see "A workstation starts the runner Job for one Item"), or refuse before it reads a repository, writes to git or to GitHub, or calls a model, and name the supported command. `apply_implement` SHALL raise `RoadmapImplementError` that names the setting. `--plan` and `--dry-run` SHALL run a step in no case.

#### Scenario: A workstation or the Service pod
- **WHEN** `devops roadmap implement --confirm` runs with `roadmap.implement.in_runner` false and no `--item`
- **THEN** the command exits 1, the message names `roadmap.implement.in_runner` and `devops k8s run-job --template runner`, the model is not asked, and no git command, no GitHub request and no cluster request runs

#### Scenario: The library
- **WHEN** `apply_implement` runs with `roadmap.implement.in_runner` false
- **THEN** it raises `RoadmapImplementError` that names `roadmap.implement.in_runner`, the model is not asked, and no git command and no GitHub request runs

### Requirement: The Service submits implement Jobs for the disjoint items of one repository
The status lane of the Service SHALL have a row `implement` after `metrics`, due every ten minutes and on a first run. It runs in the job clone. A round SHALL count the Jobs with the repository label that have not ended, against the setting `roadmap.implement.max_parallel_jobs`. It SHALL plan the Staged and Planned items of the default filter up to the free slots. It creates one Job for each from CronJob `devops-cli-runner`, in plan order. The Service SHALL run no step itself.

#### Scenario: A Staged low-effort P1 bug
- **WHEN** the Kubernetes API is faked with CronJob `devops-cli-runner`, and a round of the row runs on a Staged Ready P1 bug of low effort
- **THEN** the API receives one Job create, and a second round with the Job still running creates no second Job

#### Scenario: A running Job of another item
- **WHEN** a Job of the repository has no Complete or Failed condition and carries the item label of one item, a second Staged item is ready with a disjoint change set, and the setting is 2
- **THEN** the round creates one Job, for the second item

#### Scenario: The template is missing
- **WHEN** CronJob `devops-cli-runner` does not exist
- **THEN** the round raises an error that names the CronJob and the namespace, and creates no Job

#### Scenario: A Planned item
- **WHEN** the plan of a Ready P1 bug of low effort is on `origin/main` and its branch is gone
- **THEN** the round creates one Job with the args of that item

### Requirement: The Job gets the args of its item and a token for one repository
The Job SHALL have the args `roadmap implement --repo <repo> --item <number> --confirm` and the environment variable `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` set to the repository. The round SHALL record the name of the Job in `implement.job` and clear `implement.job_state` before it creates the Job.

#### Scenario: The Job is read
- **WHEN** a round created the Job for item 1 of `example/project`
- **THEN** the container args are those args, the variable holds `example/project`, and the record of item 1 holds the Job's name and no `implement.job_state`

### Requirement: A later round reports the Job that ended
A round SHALL read the Job of each item whose record holds `implement.job` and no `implement.job_state`. It SHALL record `implement.job_state` as `succeeded` or `failed` for a Job that ended (Complete or Failed), and as `gone` for a Job that no longer exists. Its comment on the item SHALL hold the marker of the implement job, the state and the last lines of the pod's log, decoded and masked of secrets, in a fenced block. A log that the API refuses SHALL not block the report.

#### Scenario: A log with a check mark and several lines
- **WHEN** the log of the pod of a Job that left no result is the bytes of two lines, the first with a check mark and the second with a token
- **THEN** the comment holds a fenced block with the two lines on two lines, the check mark as the character, the token masked, and no `b'` prefix

#### Scenario: A log with a run of backticks
- **WHEN** a line of the log of a Job that left no result holds a run of three backticks
- **THEN** the fence of the block is longer than that run

#### Scenario: A log the API refuses
- **WHEN** the API refuses to read the log of the pod of a Job that failed and left no result
- **THEN** the item gets the comment without a log, `implement.job_state` is `failed`, and the next round raises no error

#### Scenario: A Job that is gone
- **WHEN** the record of an item names a Job that the API does not list
- **THEN** `implement.job_state` is `gone`, and the item gets a comment that the Job no longer exists

### Requirement: A Job that leaves its item eligible stops the item
When a reported Job leaves its item neither In Review nor stopped, and its result is not `drafted`, `yielded` or `returned`, the round SHALL set the item Blocked and record `implement.stopped` as `job`, except for a left-out Job that counts no attempt. No Job SHALL be created for the item before a clear rule runs.

#### Scenario: A Job that failed
- **WHEN** the Job of an item has the condition Failed, the item is In Progress, the record holds no `implement.result`, and no continuation applies to it
- **THEN** the item gets a comment with the state `failed` and the tail of the log
- **AND** `implement.job_state` is `failed`, the Status is Blocked, and `implement.stopped` is `job`
- **AND** the next round creates no Job for the item

### Requirement: A runner process cannot be read by its own shell
Before the first step, the job in a runner SHALL clear the dumpable flag of its own process with `prctl(PR_SET_DUMPABLE, 0)`, so that no child reads `/proc/<pid>/environ` of the job. A call that the kernel refuses SHALL make `apply_implement` raise `RoadmapImplementError`, and no step SHALL run. The step of the agent SHALL get none of the variables of the job, except `UV_CACHE_DIR`, `UV_PYTHON`, `PYTEST_XDIST_AUTO_NUM_WORKERS`, `DEVOPS_CLI_BROKER_URL` and `DEVOPS_CLI_BROKER_TOKEN`.

#### Scenario: A child reads the environment of its parent
- **WHEN** a process sets the flag, holds a variable in its starting environment, and starts a child that opens `/proc/<parent pid>/environ`
- **THEN** the child gets `PermissionError`

#### Scenario: The refusal
- **WHEN** `prctl` returns -1 and `apply_implement` runs a plan
- **THEN** `apply_implement` raises `RoadmapImplementError` that names `PR_SET_DUMPABLE`, and no step, no model request and no program runs

### Requirement: The job runs no step without a token for its repository
Before any step, `devops roadmap implement --confirm` and `apply_implement` SHALL raise `RoadmapImplementError` unless the process acts as the GitHub App and `service.github_app.token_repository` equals the repository of the plan. The message SHALL name the setting. A Job made by `devops k8s run-job` SHALL get that setting from `--repo`, and `run-job` SHALL refuse the runner template without `--repo`.

#### Scenario: A token for every repository
- **WHEN** `service.github_app.token_repository` is empty or names another repository
- **THEN** `apply_implement` raises `RoadmapImplementError` that names the setting, the model is not asked, and no git command and no GitHub request runs

#### Scenario: A process that is not the App
- **WHEN** the process does not hold the private key of the GitHub App
- **THEN** `apply_implement` raises `RoadmapImplementError` before any step

#### Scenario: run-job
- **WHEN** `devops k8s run-job --template runner -- roadmap implement --item 7` runs with no `--repo`
- **THEN** the command exits 1, names `--repo`, and sends no request

### Requirement: The Job is recorded before it is created
The round SHALL record the name of the Job in `implement.job` and the digest of the runner image in the template of CronJob `devops-cli-runner` in `implement.job_digest`, and clear `implement.job_state`, before it creates the Job. The round SHALL read the CronJob one time for each create, and take the digest and the Job from that read. A create that fails SHALL remove the record of the Job. So a Job that no record names does not exist, and an item whose Job dies early is reported and stopped.

#### Scenario: The order
- **WHEN** a round creates the Job for item 1
- **THEN** the record of item 1 holds the name and the digest when the API receives the create

#### Scenario: A refused create
- **WHEN** the API refuses the create
- **THEN** the round raises `ClusterJobError` and the record of the item holds no Job

### Requirement: A round of another lane that has not ended does not delay the implement row
The row `implement` SHALL run in a lane that holds no row that calls a model. A poll SHALL make it due by its interval, whether or not a round of another lane of the same repository is running. A suspended `implement` row in the ledger of failed rounds SHALL stay suspended until the hour ends, and a ledger record that holds an entry of the row SHALL load.

#### Scenario: The model lane is in a long refine round
- **WHEN** the lane of `refine`, a row of the earlier model lane, runs a refine round that has not ended, and a poll reaches each lane of the repository
- **THEN** the lanes of `metrics` and `implement` run their rows while the refine round is still running

#### Scenario: The rows of each lane
- **WHEN** the default lanes are read
- **THEN** the lane `implement` holds the row `implement` alone

#### Scenario: A suspended row keeps its suspension
- **WHEN** the record of failed rounds holds an entry of the row `implement` at the limit of rounds, and the lane of the row runs a round on the same input
- **THEN** the record loads, the row does not run, and the gauge `devops_cli_service_job_suspended` for the row is 1

#### Scenario: A suspended row runs again in a later hour
- **WHEN** the row `implement` failed its limit of rounds in a row, its fault is fixed, and a poll round of a later hour runs on the lane of the row
- **THEN** the row runs, with no webhook

### Requirement: A workstation starts the runner Job for one Item
`devops roadmap implement --item <n> --confirm` with `roadmap.implement.in_runner` false SHALL start the runner Job through the code of `devops k8s run-job --template runner`, with the args `roadmap implement --repo <repo> --item <n> --confirm`. The repository SHALL be `--repo` or the origin of the checkout. The command SHALL follow the log and exit with the exit code of the container, or with `--no-wait` print the name of the Job.

#### Scenario: A Ready Item
- **WHEN** the command runs for a Ready Item of `example/project` with the cluster faked
- **THEN** one Job is created from CronJob `devops-cli-runner` with the args `roadmap implement --repo example/project --item 7 --confirm` and the token repository `example/project`, and the first exit code that is not 0 of its containers is the exit code of the command

#### Scenario: No wait
- **WHEN** the command runs with `--no-wait`
- **THEN** the Job is created, its name is printed, and the log is not followed

### Requirement: A start from a workstation is refused when it cannot succeed
Before it creates the Job, the command SHALL refuse an Item that an agent or a person claimed, an Item whose Status is neither Ready nor Planned, a closed issue or an issue that is no Item, a repository that is not `owner/name`, and a repository that has a runner Job that has not ended. With `--confirm` it SHALL also refuse `--source`, `--filter`, `--limit`, `--no-rebase` and a missing `--item`, and name the `run-job` command.

#### Scenario: A claimed Item
- **WHEN** the Item holds `owner/human` or `owner/agent`
- **THEN** the command exits 1, names the owner, and creates no Job

#### Scenario: An Item that is not ready to implement
- **WHEN** the Item is New, In Progress, In Review or Blocked, or the issue is closed or is no Item of the roadmap
- **THEN** the command exits 1, names the Status or the cause, and creates no Job

#### Scenario: A running Job
- **WHEN** a Job of the repository carries the label `implement-repo` and has no Complete or Failed condition
- **THEN** the command exits 1, names the Job, and creates no Job

#### Scenario: An option that needs the runner
- **WHEN** the command runs with `--confirm` and `--source`, `--filter`, `--limit` or `--no-rebase`
- **THEN** the command exits 1, names the option and the `run-job` command, and sends no request

#### Scenario: A repository that is no owner and name
- **WHEN** `--repo` is `../..`, `owner/..` or has no slash
- **THEN** the command exits non-zero, reads no Item, and creates no Job

#### Scenario: A step with confirm
- **WHEN** the command runs with `--group` and `--confirm`
- **THEN** the command exits 1, and the message names `devops roadmap implement --item <n> --confirm`

### Requirement: A dry run of the start prints the Job
`devops roadmap implement --item <n> --dry-run` with `roadmap.implement.in_runner` false SHALL make no request and SHALL print the requests of the start, the read of the Item and the Job included. It SHALL ignore `--source`, `--filter` and `--limit`.

#### Scenario: A dry run
- **WHEN** the command runs with `--item 7 --dry-run`
- **THEN** no process starts, no GitHub request is made, and the output names CronJob `devops-cli-runner`, the args of the Job and the read of the Item

#### Scenario: A dry run with an option that needs the runner
- **WHEN** the command runs with `--item 7 --dry-run --limit 2`
- **THEN** the output is the same plan and the command exits 0

### Requirement: The report of a Job names its image digest
The comment that reports a Job that ended SHALL name `implement.job_digest` when the record holds it.

#### Scenario: A Job that failed
- **WHEN** the round reports a Job whose record holds a digest
- **THEN** the comment names that digest

### Requirement: The job runs a project step only where the target declares it
The job SHALL run the docs step and the archive step only when the default branch of the target repository declares the step in `.devops/roadmap.toml` under `[implement.steps]`. The job SHALL read the file from the default branch and SHALL NOT read the checkout. A default branch with no file SHALL declare no step. A file that is not valid SHALL stop the item and run no step.

#### Scenario: A target with no declaration skips the docs step
- **WHEN** the default branch of the target holds no `.devops/roadmap.toml` and the job reaches `_finish_change` or `_scoped_rounds`
- **THEN** the job runs no docs command and the job ends with a pull request

#### Scenario: A target with no declaration skips the archive step
- **WHEN** the default branch of the target holds no `.devops/roadmap.toml` and the job reaches `_finish_change`
- **THEN** the job archives no change folder and does not fail, and the pull request is ready with the change not archived

#### Scenario: An agent edit of the declaration changes no step
- **WHEN** an agent adds or removes the declaration in the checkout and the default branch is unchanged
- **THEN** the job runs the steps that the default branch declares and no other

#### Scenario: A target that declares the steps runs them
- **WHEN** the default branch declares `docs = true` and `archive = true`
- **THEN** the job runs the docs command and archives the change folder

#### Scenario: A declaration that is not valid
- **WHEN** the file on the default branch names a step that does not exist
- **THEN** the job stops the item with the path of the file in the reason and runs no step

### Requirement: The comment of the job names each skipped step
The comment of the job on the pull request SHALL name each step that the job skipped and the file that did not declare it.

#### Scenario: Steps skipped
- **WHEN** the job skips the docs step and the archive step
- **THEN** the comment lists `step docs` and `step archive` as skipped

#### Scenario: Steps run
- **WHEN** the job runs both steps
- **THEN** the comment names no skipped step

### Requirement: The Service sizes the runner Job from the plan
The Service SHALL choose the CPU and the memory of the container `agent` of a runner Job from the table `RUNNER_SIZES` by the number of files that the plan names: the small row (CPU 2, memory 5Gi) for at most 10 files, and the large row (CPU 4, memory 11Gi) for more. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` SHALL keep the small row of the template, and the other values of the template SHALL stay.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates a Job for a plan whose tasks name 3 files, and another round creates a Job for a plan whose tasks name 12 files
- **THEN** the first Job requests and limits 2 CPU and 5Gi, the second requests and limits 4 CPU and 11Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: Every row
- **WHEN** a test reads the resources of each row of the table
- **THEN** the limits of each row are equal to its requests

### Requirement: The files of a plan are the paths in its tasks
The Service SHALL count the distinct file paths in the code spans of `tasks.md`, read at the revision that holds the plan: `origin/<default branch>` for a Planned item and `origin/<branch>` for a Staged item. A change that is archived at that revision SHALL count zero files.

#### Scenario: Paths are counted once
- **WHEN** the tasks name the same file in several tasks, and name commands and settings in code spans
- **THEN** the count holds each file path once and holds no command and no setting

#### Scenario: A Planned item
- **WHEN** the plan of a Planned item is on the default branch and names 11 files
- **THEN** the Job of the item has the large row

### Requirement: The worker count of a runner Job equals its CPU limit
The Service SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` of the Job to the CPU limit of the same Job, and the CPU request SHALL equal the CPU limit.

#### Scenario: Every row
- **WHEN** a test reads each row of the table and the Job that the Service creates for it
- **THEN** the CPU request, the CPU limit and the value of `PYTEST_XDIST_AUTO_NUM_WORKERS` are equal

### Requirement: The size table cites its measurements
Each row of `RUNNER_SIZES` SHALL name the measured Job sample and its peak memory, and the peak SHALL be at most 80 % of the memory of the row, the room of T1 in the Kubernetes guideline.

#### Scenario: The rows
- **WHEN** a test reads the table
- **THEN** each row has a sample name and a peak, and its peak is at most 80 % of its memory

### Requirement: The Service clears the result when it records a Job
The Service SHALL clear `implement.result` in the write that records a new Job of an item.

#### Scenario: A Job that dies before its first write
- **WHEN** the record of an item holds `implement.result` equal to `yielded` and a round creates a Job for the item
- **THEN** the record holds `implement.job` and no `implement.result`

### Requirement: The report reads the result of a Job
The round SHALL read `implement.result` when it reports a Job that ended. A Job with the result `drafted`, `yielded` or `returned` SHALL cause no stop of the item, and `skipped` follows the rules for a left-out Job. A Job with no result SHALL get its stop and its class from the Status of the item and the tail of its log, with `classify_failure`.

#### Scenario: A yielded Job
- **WHEN** the Job of an item ended, the item is In Progress, and the record holds `implement.result` equal to `yielded`
- **THEN** the round records `implement.job_state`, sets no Status, and records no `implement.stopped`

#### Scenario: A Job with no result
- **WHEN** the Job of an item failed, the item is In Progress, the record holds no result, and the log holds an out-of-memory line
- **THEN** the round records the class `oom` and sets the item Blocked

### Requirement: A round reports the Job of a closed item that the cluster holds
A round SHALL report the Job of a closed item whose record holds `implement.job` and no `implement.job_state` while the cluster lists that Job, and SHALL NOT stop a closed item. A round SHALL NOT report the Job of a closed item that the cluster no longer lists.

#### Scenario: The pull request merged before the report
- **WHEN** the item of a Job closes and the Job then ends Complete
- **THEN** the next round reports the Job once, `implement.job_state` is `succeeded`, `implement.stopped` is not set, and the series with `result` `succeeded` increases by one

#### Scenario: A closed item whose Job is gone
- **WHEN** a closed item records a Job that the cluster does not list
- **THEN** the round records no state and no counter changes

### Requirement: A runner Job writes the disk use of its home volume
In a runner Job, the end of each step of the agent and each stop of the job SHALL write one line to the Job log with the step, the bytes on the disk of the worktree and the home, and their 8 largest folders, largest first. The line SHALL read `du -x -B1 -d 1 <worktree> <home>` and SHALL name a folder of the worktree as `worktree/<name>`. Outside a runner Job, the job SHALL read no disk use.

#### Scenario: The end of a step in a runner Job
- **WHEN** a step ends in a runner Job, and du reports the worktree with `.data`, `.venv`, `mutants`, `src`, `tests` and `docs`, and home with `.cache`, `.data` and `.config`
- **THEN** the Job log holds one line with the total of the two arguments and the 8 largest folders, and `.config` is not in it

#### Scenario: A stop of the job
- **WHEN** group 2 of an item stops in a runner Job
- **THEN** the last disk use line of the Job log names the step `group 2`

#### Scenario: Outside a runner Job
- **WHEN** a step ends and `roadmap.implement.in_runner` is false
- **THEN** no `du` command starts and the log holds no disk use line

### Requirement: The round comments only on a Job that left no result
The round SHALL comment on the item only for a Job whose runner left no result, or for a Job that is gone. A Job whose runner wrote its result, a stop included, SHALL get no comment: the comment of the runner is the report of the run, and the record holds the state and the digest of the Job.

#### Scenario: A Job that succeeded
- **WHEN** the Job of an item has the condition Complete, the item is In Review, and the record holds `implement.result` equal to `drafted`
- **THEN** the item gets no comment, `implement.job_state` is `succeeded`, and the Status stays In Review

#### Scenario: A Job whose runner wrote its stop
- **WHEN** the Job of an item has the condition Failed, and its runner set the item Blocked with `implement.stopped` and `implement.result` equal to `stopped`
- **THEN** the item gets no comment, and `implement.job_state` is `failed`

### Requirement: The parallel limit is a setting
The Service SHALL read the setting `roadmap.implement.max_parallel_jobs` as a whole number of at least 1. It SHALL use 1 when the configuration holds no value. The setting SHALL have the default 1 and the variable `DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS`.

#### Scenario: Default limit
- **WHEN** the configuration holds no value for the parallel limit setting
- **THEN** the implement round reports a limit of 1 and creates at most one implement Job

#### Scenario: A limit of two
- **WHEN** the setting is 2 and two eligible items of one repository have disjoint change file sets
- **THEN** the round creates two implement Jobs

### Requirement: An item with a claim or a labelled Job gets no second Job
The Service SHALL create no second Job for an item with a claim or a running Job carrying its item label.

#### Scenario: Claimed item
- **WHEN** an eligible item has a claim or a running Job with its item label
- **THEN** the round creates no Job for that item and creates the Jobs of the other selected items

### Requirement: The round judges an item again before it creates its Job
Right before it creates a Job, the round SHALL judge the item again, from a fresh read, with the rules of the selection. For an item that this judge leaves out, it SHALL create no Job, record no Job on the item, and log one line that names the item.

#### Scenario: The plan is ready after the walk of the round
- **WHEN** the draft of a selected item is marked ready for review after the plan of the round and before the create
- **THEN** the round creates no Job, the record holds no `implement.job`, and the log names the item

#### Scenario: A stage Job takes the item after the walk of the round
- **WHEN** a stage Job checks a selected item out after the plan of the round and before the create
- **THEN** the round creates no Job and the item holds no `owner/service`

### Requirement: A Job that left its item out counts no attempt
For a Job with the result `skipped`, while the item had fewer than 3 such Jobs in a row, the report SHALL write no stop, no comment, no attempt count and no result line, and SHALL keep `implement.continuations`. It SHALL set an unclaimed item In Progress back to Planned or Ready and count the Job in `implement.skips`.

#### Scenario: A Staged item
- **WHEN** a round reports a Job with the result `skipped` for a Staged item that is In Progress
- **THEN** the item is Ready with no `implement.stopped`, `implement.job_state` is `succeeded`, `implement.skips` is `1`, and no counter changes

#### Scenario: A Planned item
- **WHEN** the plan of that item is on the default branch at the report
- **THEN** the item is Planned

#### Scenario: The selection takes the item again
- **WHEN** the selection still takes the item after the report
- **THEN** the round creates a Job for it

#### Scenario: A claimed item
- **WHEN** a person holds the item at the report
- **THEN** the Status and the claim of the person stay, and the item records no stop

### Requirement: A fourth Job in a row that leaves an item out stops it
After 3 Jobs in a row with the result `skipped`, the report of the next one SHALL count an attempt with the result `stopped` and SHALL stop the item as for a Job with no result. The report of a Job with another end SHALL remove `implement.skips`.

#### Scenario: Four left-out Jobs in a row
- **WHEN** the report finds the fourth Job in a row with the result `skipped`
- **THEN** the item is Blocked, `implement.stopped` is `job`, and the failure counter increases by one

#### Scenario: Another end
- **WHEN** a Job with the result `drafted` follows a left-out Job
- **THEN** the record holds no `implement.skips`
