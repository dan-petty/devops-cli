# roadmap-implement-job/runner-job Specification

## Purpose
The runner Job of an implement item: how the Service submits it, the arguments and the token that it gets, its size and resources, its isolation, the start from a workstation, and how a round reports a Job that ended.

## Requirements

### Requirement: The job runs steps only in a runner
The job SHALL run its agent only when `roadmap.implement.in_runner` is true. With it false, `--confirm` SHALL start a runner Job for the Item that `--item` names, or refuse before it reads a repository, writes to git or to GitHub, or calls a model, and name the supported command. Each confirmed phase entry SHALL raise `RoadmapImplementError` that names the setting when `roadmap.implement.in_runner` is false. `--plan` and `--dry-run` SHALL run the agent in no case.

#### Scenario: A workstation or the Service pod
- **WHEN** `devops roadmap implement --confirm` runs with `roadmap.implement.in_runner` false and no `--item`
- **THEN** the command exits 1, the message names `roadmap.implement.in_runner` and `devops k8s run-job --template runner` *(example)*, the model is not asked, and no git command, no GitHub request and no cluster request runs

#### Scenario: Confirmed phase outside a runner
- **WHEN** a confirmed phase runs with `roadmap.implement.in_runner` false
- **THEN** `require_runner` or `require_agent_runner` raises `RoadmapImplementError` that names `roadmap.implement.in_runner`, and the model is not asked

### Requirement: The Service submits implement Jobs for the disjoint items of one repository
`NO_MODEL_ROWS` SHALL run `implement` after `metrics` every seven minutes in the job clone. A round SHALL count active implement Workflows and legacy Jobs against `roadmap.implement.max_parallel_jobs`, plan Staged and Planned items for free slots, and create one Argo Workflow referencing `roadmap-implement` with `workflowTemplateRef` and `arguments` only. The Service SHALL run no step itself.

#### Scenario: A Staged low-effort P1 bug
- **WHEN** a round of the row runs on a Staged Ready P1 bug of low effort
- **THEN** the API receives one Workflow create referencing `roadmap-implement` and zero `batch/v1` Job creates, and a second round with the Workflow still running creates no second Workflow

#### Scenario: A running Job of another item
- **WHEN** an implement Workflow or Job of the repository has not ended and carries the item label of one item, a second Staged item is ready with a disjoint change set, and the setting is 2
- **THEN** the round creates one Workflow, for the second item

#### Scenario: The template is missing
- **WHEN** CronJob `devops-cli-runner` does not exist
- **THEN** the round still creates the implement Workflow referencing `roadmap-implement`, logs a warning, and records no `implement.job_digest`

#### Scenario: A Planned item
- **WHEN** the plan of a Ready P1 bug of low effort is on `origin/main` and its branch is gone
- **THEN** the round creates one Workflow referencing `roadmap-implement` with the parameters of that item

### Requirement: The Job gets the args of its item and a token for one repository
The Workflow SHALL pass `repo`, `repository`, `owner`, `name`, `lock`, `item`, `branch`, and `worktree` to `roadmap-implement`, which runs `roadmap implement --repo <repo> --item <number> --confirm --phase <step> --work /run/roadmap` and scopes `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` on `prepare` and `publish`. The round SHALL record `implement.job` and clear `implement.job_state` first.

#### Scenario: The Job is read
- **WHEN** a round created the Workflow for item 1 of `example/roadmap`
- **THEN** the Workflow `spec` holds only `workflowTemplateRef` (`roadmap-implement`) and `arguments`, the parameters hold `example/roadmap` and item 1, and the record of item 1 holds the Workflow's name and no `implement.job_state`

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
When a reported Job leaves its item neither In Review nor stopped, and its result is not `drafted` or `yielded`, the round SHALL set the item Blocked and record `implement.stopped` as `job`, except for a left-out Job that counts no attempt and for a Job of the class `job_start_failed` with a continuation left. No Job SHALL be created for a stopped item before a clear rule runs.

#### Scenario: A Job that failed
- **WHEN** the Job of an item has the condition Failed with a class other than `job_start_failed`, the item is In Progress, the record holds no `implement.result`, and no continuation applies to it
- **THEN** the item gets a comment with the state `failed` and the tail of the log
- **AND** `implement.job_state` is `failed`, the Status is Blocked, and `implement.stopped` is `job`
- **AND** the next round creates no Job for the item

#### Scenario: A Job that failed at its start
- **WHEN** the Job of an In Progress item fails with the class `job_start_failed`, and `implement.continuations` is less than `roadmap.implement.continuations_per_item`
- **THEN** the item is not Blocked, `implement.stopped` is not set, and the next round takes the item again when the lane is not held

#### Scenario: A Job that failed at its start with no continuation left
- **WHEN** the Job of an item fails with the class `job_start_failed`, and `implement.continuations` is equal to `roadmap.implement.continuations_per_item`
- **THEN** the item is Blocked, `implement.stopped` is `job`, and the next Job of the lane takes another due item

### Requirement: A runner process cannot be read by its own shell
Before it starts an agent, each phase in a runner SHALL clear the dumpable flag of its own process with `prctl(PR_SET_DUMPABLE, 0)`, so that no child reads `/proc/<pid>/environ` of the job. A call that the kernel refuses SHALL raise `RoadmapImplementError`, and no agent SHALL run. The shell of the agent SHALL get none of the variables of the job, except the cache folder of `uv`, `PYTEST_XDIST_AUTO_NUM_WORKERS` and the PATH.

#### Scenario: A child reads the environment of its parent
- **WHEN** a process sets the flag, holds a variable in its starting environment, and starts a child that opens `/proc/<parent pid>/environ`
- **THEN** the child gets `PermissionError`

#### Scenario: The refusal
- **WHEN** `prctl` returns -1 before a phase runs
- **THEN** `deny_environment_reads` raises `RoadmapImplementError` that names `PR_SET_DUMPABLE`, and no model request and no program runs

### Requirement: The job runs no step without a token for its repository
Before any step, `prepare` and `publish` SHALL raise `RoadmapImplementError` unless the process acts as the GitHub App and `service.github_app.token_repository` equals the repository of the plan. The message SHALL name the setting. A Job made by `devops k8s run-job` SHALL get that setting from `--repo`, and `run-job` SHALL refuse the runner template without `--repo`.

#### Scenario: A token for every repository
- **WHEN** `service.github_app.token_repository` is empty or names another repository
- **THEN** `require_runner` raises `RoadmapImplementError` that names the setting, the model is not asked, and no git command and no GitHub request runs

#### Scenario: A process that is not the App
- **WHEN** the process does not hold the private key of the GitHub App
- **THEN** `require_runner` raises `RoadmapImplementError` before any step

#### Scenario: run-job
- **WHEN** `devops k8s run-job --template runner -- roadmap implement --item 7` runs with no `--repo`
- **THEN** the command exits 1, names `--repo`, and sends no request

### Requirement: The Job is recorded before it is created
The round SHALL record the name of the Workflow in `implement.job` and the digest of the runner image of CronJob `devops-cli-runner` in `implement.job_digest`, and clear `implement.job_state`, before it creates the Workflow. A create that fails SHALL remove the record of the Workflow and release the service claim. So a Workflow that no record names does not exist, and an item whose Workflow dies early is reported and stopped.

#### Scenario: The order
- **WHEN** a round creates the Workflow for item 1
- **THEN** the record of item 1 holds the Workflow name when the API receives the create

#### Scenario: A refused create
- **WHEN** the API refuses the create
- **THEN** the round raises `ClusterJobError`, clears `implement.job`, and releases the service claim

#### Scenario: The digest of the runner image
- **WHEN** a round creates the Workflow for item 1 and CronJob `devops-cli-runner` names a digest
- **THEN** `implement.job_digest` of item 1 holds that digest

### Requirement: A round of another lane that has not ended does not delay the implement row
The row `implement` SHALL run in a lane that holds no row that calls a model. A poll SHALL make it due by its interval, whether or not a round of another lane of the same repository is running. A suspended `implement` row in the ledger of failed rounds SHALL stay suspended until its retry time, and a ledger record that holds an entry of the row SHALL load.

#### Scenario: The refine lane is in a long refine round
- **WHEN** the lane of `refine`, a row of `MODEL_ROWS`, runs a refine round that has not ended, and a poll reaches each lane of the repository
- **THEN** the lanes of `metrics` and `implement` run their rows while the refine round is still running

#### Scenario: The rows of each lane
- **WHEN** the default lanes are read
- **THEN** the lane `implement` holds the row `implement` alone

#### Scenario: A suspended row keeps its suspension
- **WHEN** the record of failed rounds holds an entry of the row `implement` at the limit of rounds, and the lane of the row runs a round on the same input
- **THEN** the record loads, the row does not run, and the gauge `devops_cli_service_job_suspended` for the row is 1

#### Scenario: A suspended row runs again in a later hour
- **WHEN** the row `implement` failed its limit of rounds in a row, its fault is fixed, and a poll round after its retry time runs on the lane of the row
- **THEN** the row runs, with no new input

### Requirement: A workstation starts the runner Job for one Item
`devops roadmap implement --item <n> --confirm` with `roadmap.implement.in_runner` false SHALL start the runner Job through the code of `devops k8s run-job --template runner --repo <repo> -- roadmap implement --repo <repo> --item <n> --confirm`. The repository SHALL be `--repo` or the origin of the checkout. The command SHALL follow the log and exit with the exit code of the container, or with `--no-wait` print the name of the Job.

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

### Requirement: The Service gives the runner Job the row of its job type
The Service SHALL give the container `agent` of a runner Job the size of its job type, from the CronJob templates under `k8s/devops/runner-sizes/`. The Service SHALL NOT read the plan to size a Job. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` of a runner Job SHALL keep the small row of the template.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates an implement Job for a plan whose tasks name 3 files, and another round creates one for a plan whose tasks name 12 files
- **THEN** each Job requests and limits 4 CPU and 9Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: A Job of each job type
- **WHEN** the Service builds the Job of each of the job types that run in a runner Job
- **THEN** the implement, fix-checks and infra-apply Jobs request and limit 4 CPU and 9Gi, the docs-audit Job 3 CPU and 6Gi, the infra-plan and review Jobs 1 CPU and 1Gi, and the fix-conflict Job 1 CPU and 512Mi

#### Scenario: The row
- **WHEN** a test reads the resources of the row of the table
- **THEN** the limits of the row are equal to its requests

### Requirement: The worker count of a runner Job equals its CPU limit
The Service SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` of the Job to the CPU limit of the same Job, and the CPU request SHALL equal the CPU limit.

#### Scenario: Every row
- **WHEN** a test reads each row of the table and the Job that the Service creates for it
- **THEN** the CPU request, the CPU limit and the value of `PYTEST_XDIST_AUTO_NUM_WORKERS` are equal

### Requirement: The Service clears the result when it records a Job
The Service SHALL clear `implement.result` in the write that records a new Job of an item.

#### Scenario: A Job that dies before its first write
- **WHEN** the record of an item holds `implement.result` equal to `yielded` and a round creates a Job for the item
- **THEN** the record holds `implement.job` and no `implement.result`

### Requirement: The report reads the result of a Job
The round SHALL read `implement.result` when it reports a Job that ended. A Job with the result `drafted` or `yielded` SHALL cause no stop of the item, and `skipped` follows the rules for a left-out Job. A Job with no result SHALL get its stop and its class from the Status of the item and the tail of its log, with `classify_failure`, on evidence that holds the result and the new tokens of the Job.

#### Scenario: A yielded Job
- **WHEN** the Job of an item ended, the item is In Progress, and the record holds `implement.result` equal to `yielded`
- **THEN** the round records `implement.job_state`, sets no Status, and records no `implement.stopped`

#### Scenario: A Job with no result
- **WHEN** the Job of an item failed, the item is In Progress, the record holds no result, and the log holds an out-of-memory line
- **THEN** the round records the class `oom` and sets the item Blocked

#### Scenario: A Job with no result and no token
- **WHEN** the Job of an item failed, the record holds no result and no new token, and the log ends with the line `✗ UNEXPECTED_ERROR: any text`
- **THEN** the round reports the class `job_start_failed`

#### Scenario: A Job with tokens and no result
- **WHEN** the Job of an item failed, the record holds no result and 40 new tokens, and the log holds a real mypy error line
- **THEN** the round records the class `types` and sets the item Blocked

### Requirement: A round reports the Job of a closed item that the cluster holds
A round SHALL report the Job of a closed item whose record holds `implement.job` and no `implement.job_state` while the cluster lists that Job, and SHALL NOT stop a closed item. A round SHALL NOT report the Job of a closed item that the cluster no longer lists.

#### Scenario: The pull request merged before the report
- **WHEN** the item of a Job closes and the Job then ends Complete
- **THEN** the next round reports the Job once, `implement.job_state` is `succeeded`, `implement.stopped` is not set, and the series with `result` `succeeded` increases by one

#### Scenario: A closed item whose Job is gone
- **WHEN** a closed item records a Job that the cluster does not list
- **THEN** the round records no state and no counter changes

### Requirement: The round comments only on a Job that left no result
The round SHALL comment on the item only for a Job whose runner left no result, or for a Job that is gone. A Job whose runner wrote its result, a stop included, SHALL get no comment: the comment of the runner is the report of the run, and the record holds the state and the digest of the Job.

#### Scenario: A Job that succeeded
- **WHEN** the Job of an item has the condition Complete, the item is In Review, and the record holds `implement.result` equal to `drafted`
- **THEN** the item gets no comment, `implement.job_state` is `succeeded`, and the Status stays In Review

#### Scenario: A Job whose runner wrote its stop
- **WHEN** the Job of an item has the condition Failed, and its runner set the item Blocked with `implement.stopped` and `implement.result` equal to `stopped`
- **THEN** the item gets no comment, and `implement.job_state` is `failed`

### Requirement: The parallel limit is a setting
The Service SHALL read the setting `roadmap.implement.max_parallel_jobs` as a whole number of at least 1. It SHALL use 1 when the configuration holds no value. The setting SHALL have the default 1 and the variable `DEVOPS_CLI_ROADMAP_IMPLEMENT_MAX_PARALLEL_JOBS`. The limit SHALL count the Workflows and the Jobs of one repository only.

#### Scenario: Default limit
- **WHEN** the configuration holds no value for the parallel limit setting
- **THEN** the implement round reports a limit of 1 and creates at most one implement Job

#### Scenario: A limit of two
- **WHEN** the setting is 2 and two eligible items of one repository have disjoint change file sets
- **THEN** the round creates two implement Jobs

#### Scenario: Two repositories with a limit of one
- **WHEN** the test `test_two_repositories_run_one_implement_workflow_each_at_one_time` in `tests/roadmap/implement/test_roadmap_implement_submit.py` runs two rounds for each of two repositories, each with two due items and disjoint plans, and the setting is 1
- **THEN** the cluster holds one implement Workflow for each repository, and the two have different names, repository labels and lock parameters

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

### Requirement: The runner Job names its branch and its lane clone
The Service SHALL set the annotation roadmap.devops-cli/branch to the branch of the item and the annotation roadmap.devops-cli/worktree to the clone path of the round that submits the Job, on each implement Job it creates for an item and on the pod template of that Job.

#### Scenario: A runner Job carries its branch and lane clone
- **WHEN** A test runs the implement round of item 4621 on branch feat/4621-demo in a clone under a temporary folder, with a fake Kubernetes client.
- **THEN** The metadata of the created Job and of its pod template hold roadmap.devops-cli/branch with feat/4621-demo and roadmap.devops-cli/worktree with the clone path of the round.

### Requirement: A measured job type has the peak plus 50 % as its memory
The memory of the row of a job type that a measurement sizes SHALL be the highest working set of the container `agent` over 7 days plus 50 %, rounded up to a whole GiB, or to 512 MiB under 1 GiB. The memory limit SHALL equal the request. A job type with no measurement SHALL keep the first row.

#### Scenario: The rows of the measured job types
- **WHEN** a test reads the peak of each row of a measured job type
- **THEN** the memory of the row is at least 1.5 times the peak, and less than 1.5 times the peak plus 1 GiB

#### Scenario: The measurement of the first row
- **WHEN** a reviewer compares 9Gi with the highest working set of `agent` in the 7 days to 2026-12-25, which is 5.75 GiB over 73 fix-checks pods and 5.14 GiB over 63 implement pods
- **THEN** 9Gi is 5.75 GiB plus 50 %, rounded up to a whole GiB

#### Scenario: A run of the whole test suite in the first row
- **WHEN** the agent runs the whole devops-cli test suite, which reached 16,804 MiB on 2026-12-18
- **THEN** the run does not fit in 9Gi, the kernel kills the container, and the run has the class `oom`

### Requirement: The implement WorkflowTemplate splits phases into ordered step pods
WorkflowTemplate `roadmap-implement` SHALL run `prepare`, `agent`, and `publish` in order as separate step pods sharing one PVC (`volumeClaimGC: OnWorkflowCompletion`), retrying exit 75 up to 3 times, with item mutex `item-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`, semaphore `implement`, and `automountServiceAccountToken: false`. Only `agent` SHALL read `devops-jobs-llm-key` and omit `/run/roadmap/state`; `publish` SHALL mount `run` and `state` read-only.

#### Scenario: Manifest structure and secret split
- **WHEN** `k8s/devops/workflowtemplate-roadmap-implement.yaml` is loaded and checked against `kubeconform`, `kube-linter`, and `argo-lint`
- **THEN** all three checks pass, steps run in order `prepare` -> `agent` -> `publish`, `agent` holds only `devops-jobs-llm-key`, and `agent` omits the `state` volume mount

### Requirement: Projected config volume mounts devops-cli-config-overrides
The projected `config` volume of `WorkflowTemplate` `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL mount ConfigMaps `devops-cli-config` and `devops-cli-config-overrides`.

#### Scenario: WorkflowTemplate config volume names both layered ConfigMaps
- **WHEN** `tests/k8s/test_k8s_cluster_job.py::test_workflowtemplate_roadmap_implement_manifest_contract` inspects `spec.volumes` of `k8s/devops/workflowtemplate-roadmap-implement.yaml`
- **THEN** the `config` projected volume lists `devops-cli-config` and `devops-cli-config-overrides`

### Requirement: Implement WorkflowTemplate agent CPU and test workers
The `agent` container of `WorkflowTemplate` `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL set a 4 CPU request, a 4 CPU limit, and `PYTEST_XDIST_AUTO_NUM_WORKERS` to `4`.

#### Scenario: Implement WorkflowTemplate CPU and workers equal 4
- **WHEN** the manifest is rendered
- **THEN** the `agent` container sets both `requests.cpu` and `limits.cpu` to `4` and `PYTEST_XDIST_AUTO_NUM_WORKERS` to `4`

### Requirement: The pods of an ended implement Workflow are deleted after a delay
WorkflowTemplate `roadmap-implement` SHALL set `podGC.strategy` to `OnWorkflowCompletion` and `podGC.deleteDelayDuration` to `30m`, so that the pods of a Workflow in any end phase, a `Failed` Workflow included, are deleted 30 minutes after the end. The delay SHALL stay above the worst reader gap of 902 s: the report of the `implement` row (571 s) plus the read of the `recover` row (331 s).

#### Scenario: Manifest holds the strategy and the delay
- **WHEN** the command `kubectl kustomize k8s/devops | yq -e 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement" and .spec.podGC.strategy == "OnWorkflowCompletion" and .spec.podGC.deleteDelayDuration == "30m") | .metadata.name'` runs on this checkout
- **THEN** it prints `roadmap-implement` and exits 0, and on a checkout with `podGC.strategy: OnWorkflowSuccess` it prints `Error: no matches found` and exits 1

#### Scenario: Manifest accepted by the validators
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** both checks pass for `k8s/devops/workflowtemplate-roadmap-implement.yaml` with the `podGC` fields above

#### Scenario: A Failed Workflow leaves no pod
- **WHEN** the live check of the Workflow follow-up runs on a managed implement Workflow that was made after the Argo CD sync of the `podGC` change and ended `Failed` 35 minutes or more ago
- **THEN** the command `kubectl -n devops get pods -l workflows.argoproj.io/workflow=<name> --no-headers` prints no pod, and the query `ALERTS{alertname="KubeContainerWaiting",namespace="devops"}` has no series for it

### Requirement: A held lane has a limit of no Job or of one test Job
While the implement lane of a repository is held, the limit of its running implement Jobs SHALL be 0 in place of `roadmap.implement.max_parallel_jobs`. The limit SHALL be 1 when the digest of the runner image of CronJob `devops-cli-runner` differs from the digest in the record of the failures in a row, or 1 hour after the last failure. A digest that is not known SHALL show no new image. The limit SHALL count each running Job, also one that started before the hold.

#### Scenario: The fourth Job
- **WHEN** 3 Jobs of a repository failed in a row with the class `job_start_failed`, the runner image did not change, and an item is due less than 1 hour later
- **THEN** the round creates no Job, and the record and the Status of the item do not change

#### Scenario: Two due items and one test Job
- **WHEN** the lane is held, the runner image is new or the last failure is 2 hours old, `roadmap.implement.max_parallel_jobs` is 2, and two items with disjoint change sets are due
- **THEN** the round creates exactly one Job

#### Scenario: A round while the test Job runs
- **WHEN** the lane is held, a test Job runs, `roadmap.implement.max_parallel_jobs` is 2, and a second item with a disjoint change set is due
- **THEN** the round creates no second Job

#### Scenario: A test Job that fails at its start again
- **WHEN** the test Job of a new runner image fails with 0 tokens
- **THEN** the lane stays held with the same start time, and the next round creates no Job

#### Scenario: A test Job that recorded tokens
- **WHEN** a test Job recorded 40 tokens and then failed at a type check
- **THEN** the item is Blocked with the class `types`, and the lane is not held

#### Scenario: A runner digest that is not known
- **WHEN** the lane is held, the last failure is 20 minutes old, and CronJob `devops-cli-runner` does not exist
- **THEN** the round creates no Job

#### Scenario: Another repository
- **WHEN** the lane of one repository is held and an item of another repository is due
- **THEN** the round of the other repository creates the Job of its item

### Requirement: A round logs the hold
A round of a held lane whose limit is 0 SHALL log one INFO line with the repository, the start time of the hold and its cause.

#### Scenario: A held lane
- **WHEN** a round runs for `example/app`, whose lane is held since 2026-12-14T02:00:00Z
- **THEN** the log holds one line that names `example/app`, `2026-12-14T02:00:00Z` and `job_start_failed`

### Requirement: The pod of prepare asks for the room of the pod of agent
The container `agent` of WorkflowTemplate `roadmap-implement` SHALL have the CPU and the memory of the CronJob template `devops-cli-runner`, each limit equal to its request. The pod of `prepare` SHALL request the same CPU and memory as the pod of `agent` with its sidecar, because the claim `run` ties each later pod to the node of `prepare`.

#### Scenario: The size of the agent container
- **WHEN** `test_the_agent_of_an_implement_workflow_has_the_size_of_the_default_runner` reads the WorkflowTemplate and the CronJob template
- **THEN** the CPU and the memory of the two `agent` containers are equal, 4 CPU and 9Gi

#### Scenario: A node with too little room for the agent pod
- **WHEN** a test compares the sum of the requests of the pod `prepare` with the sum of the requests of the pod `agent`, native sidecars included
- **THEN** the CPU and the memory are equal, so the scheduler puts `prepare` only on a node that has room for `agent`

#### Scenario: One pod gets another size
- **WHEN** a change gives `agent` or its sidecar another request and leaves `prepare` as it is
- **THEN** the test `test_the_prepare_pod_of_an_implement_workflow_asks_for_the_room_of_the_agent_pod` fails
