# roadmap-implement-job/deadline Specification

## Purpose
The deadline of a runner Job: the short first deadline, the progress events that extend it, the stall time and the ceiling, and the continuation of a Job that ended without a result.

## Requirements

### Requirement: A runner Job starts with a short deadline and an annotation
The Service SHALL create the runner Job with `activeDeadlineSeconds` equal to `roadmap.implement.deadline_extension_seconds` and the annotation `roadmap.devops-cli/progress-at`. A Job that the Service did not annotate SHALL keep its deadline.

#### Scenario: A created Job
- **WHEN** a round creates the Job of an item
- **THEN** the Job spec holds the extension step as `activeDeadlineSeconds` and the annotation holds the time of the create

#### Scenario: A Job without the annotation
- **WHEN** a Job of the repository has no annotation `roadmap.devops-cli/progress-at` and its log changes
- **THEN** the Service patches nothing

### Requirement: A changed log is a progress event
In each round, for each annotated Job of the repository that has not ended and has a start time, the Service SHALL compare the digest of the last lines of its log with the annotation `roadmap.devops-cli/progress`. A digest that differs is a progress event. An empty log, or a log that the API refuses, SHALL NOT be a progress event.

#### Scenario: A log that changed
- **WHEN** the last lines of the log of an annotated Job differ from the lines of the last round
- **THEN** the Service stores the new digest and the time in the annotations

#### Scenario: A log the API refuses
- **WHEN** the API refuses to read the log of an annotated Job
- **THEN** the round raises no error and makes no progress event

#### Scenario: A Job whose pod has not started
- **WHEN** a Job of the repository has no start time
- **THEN** the Service patches nothing

### Requirement: A progress event extends the deadline
On a progress event the Service SHALL set `activeDeadlineSeconds` to the smaller of the ceiling and the greater of the deadline in force and the seconds since the Job started plus the extension step, and SHALL store the digest and the time in the annotations.

#### Scenario: A replay that makes progress for three hours
- **WHEN** the Job log changes before each round for three hours of the faked clock, with the default settings
- **THEN** the Job is not past its deadline at any round, and `activeDeadlineSeconds` is never above the ceiling

#### Scenario: The Job spec shows the deadline
- **WHEN** a round saw progress at 1800 seconds after the Job started, with an extension of 3600
- **THEN** the Job spec holds `activeDeadlineSeconds` 5400

#### Scenario: The deadline stops at the ceiling
- **WHEN** a progress event comes at a time where the start plus the extension is above the ceiling
- **THEN** `activeDeadlineSeconds` equals the ceiling

#### Scenario: The deadline never goes down on progress
- **WHEN** a progress event comes while `activeDeadlineSeconds` is above the start plus the extension
- **THEN** the Job keeps its deadline

### Requirement: A run that makes no progress ends at the stall time
When the log of an annotated Job or active implement Workflow has not changed for `roadmap.implement.deadline_stall_seconds` from `roadmap.devops-cli/progress-at`, the Service SHALL end it (`activeDeadlineSeconds` for a Job, `spec.shutdown: Terminate` for a Workflow), set `roadmap.devops-cli/stalled`, and log the stall. The report comment SHALL name the stall time.

#### Scenario: A replay that makes none
- **WHEN** the Job log does not change for the stall time and a round runs
- **THEN** the Job spec holds a deadline equal to the seconds since the start, and the annotation `roadmap.devops-cli/stalled` is set

#### Scenario: A silent wait below the stall time
- **WHEN** the Job log does not change for less than the stall time
- **THEN** the Service changes no deadline

#### Scenario: An empty log
- **WHEN** the Job log is empty and the stall time has not passed
- **THEN** the Service changes no deadline

#### Scenario: The report names the stall
- **WHEN** a round reports a Job or Workflow that ended and has the annotation `roadmap.devops-cli/stalled`
- **THEN** the comment on the item names the stall time

#### Scenario: A stalled implement Workflow
- **WHEN** an annotated implement Workflow with a Running Pod node has no log change for the stall time and a round runs
- **THEN** the Service patches `spec.shutdown` to `Terminate` and sets the annotation `roadmap.devops-cli/stalled`

### Requirement: The trace shows each deadline change
Each extension and each stall SHALL be a span `implement.deadline` with the attributes `job`, `deadline.previous_seconds`, `deadline.seconds` and `reason`. The reason SHALL be `progress`, `progress, ceiling` or `stall`. A progress event that changes no deadline SHALL make no span.

#### Scenario: An extension
- **WHEN** a round extends the deadline of a Job
- **THEN** the tracer sends a span `implement.deadline` with the Job name, the old and the new deadline and the reason `progress`

#### Scenario: A stall
- **WHEN** a round ends a Job for a stall
- **THEN** the tracer sends a span `implement.deadline` with the reason `stall`

### Requirement: The extension, the stall and the ceiling are settings
The settings `roadmap.implement.deadline_stall_seconds` (default 4200), `roadmap.implement.deadline_extension_seconds` (default 5400) and `roadmap.implement.deadline_ceiling_seconds` (default 14400) SHALL set the stall time, the extension step and the ceiling, and each SHALL have an environment variable. The configuration SHALL refuse a stall above the extension, an extension above the ceiling, and a ceiling above 14400.

#### Scenario: The defaults
- **WHEN** the configuration is loaded with no value for the three settings
- **THEN** they are 4200, 5400 and 14400

#### Scenario: A stall above the extension
- **WHEN** the stall is set above the extension
- **THEN** the configuration is refused

#### Scenario: A ceiling above the cap
- **WHEN** the ceiling is set to 14401
- **THEN** the configuration is refused

### Requirement: The default stall covers the silent waits of the runner
The default stall SHALL be at least 600 seconds above the longest wait in which the runner writes no log line, and the default extension SHALL be at least the stall plus the interval of the `implement` row plus the interval of a tick of the Service.

#### Scenario: The defaults cover the silent waits
- **WHEN** a test reads the constants of the runner
- **THEN** the default stall is at least the longest of the command timeout and the model call timeout plus 600 seconds, and the default extension is at least the stall plus the interval of the row and the tick of the Service

### Requirement: The Service continues a Job that ended without a result
A round SHALL clear the stop of an item with the rule `continue` when `implement.stopped` is `job`, the class in `implement.failure` has the action `retry` in `ACTION_BY_CLASS`, and `implement.continuations` is less than `roadmap.implement.continuations_per_item`. A clear SHALL remove `implement.stopped`, `implement.failure` and the failed check, and set the Status to Ready or Planned.

#### Scenario: A Job that was killed
- **WHEN** the Job of an item ended Failed with no result, its log shows no known cause, and `implement.continuations` is not set
- **THEN** the round reports the Job and sets `implement.stopped` to `job` and the class to `ci_infra`
- **AND** the round clears the stop by the rule `continue` and makes a new Job for the same item that takes the branch from `origin`

#### Scenario: A Job that the Service ended by its stall
- **WHEN** the Service ended a Job by its stall and the report gives the class `timeout`
- **THEN** the round continues the item

#### Scenario: A Job that no longer exists
- **WHEN** the record of an item names a Job that the API does not list
- **THEN** the round reports the state `gone` and continues the item

#### Scenario: A class that a new attempt cannot fix
- **WHEN** the log of the Job that ended with no result shows an out-of-memory kill, so the class is `oom` with the action `raise_limit`
- **THEN** the item stays Blocked, `implement.continuations` is not set, and the API receives no Job create until a comment `implement: retry`

#### Scenario: An out-of-memory kill that the log does not show
- **WHEN** a Job ends with no result and its log holds no sign of a memory limit
- **THEN** the class is `ci_infra` and the round continues the item, because the Service reads no pod status

#### Scenario: A stop that the runner wrote
- **WHEN** an item is Blocked with `implement.stopped` as `group 1` and the class `provider`
- **THEN** the rule `continue` does not clear it

### Requirement: The continuations of an item are a setting
The setting `roadmap.implement.continuations_per_item` SHALL default to 2, SHALL refuse a count below 0, and SHALL turn the rule `continue` off at 0.

#### Scenario: The default
- **WHEN** no config file and no variable set the value
- **THEN** `roadmap.implement.continuations_per_item` is 2

#### Scenario: The limit is 0
- **WHEN** `roadmap.implement.continuations_per_item` is 0 and the Job of an item ends with no result
- **THEN** the item stays Blocked and the API receives no Job create

#### Scenario: A negative count
- **WHEN** the variable `DEVOPS_CLI_ROADMAP_IMPLEMENT_CONTINUATIONS_PER_ITEM` is -1
- **THEN** the load of the settings fails with an error that says the value must be greater than or equal to 0

### Requirement: A continuation is counted
A continuation SHALL set `implement.continuations` to the old count plus 1. The record SHALL hold a count and no other data. The count SHALL stay after a clear, and a comment `implement: retry` SHALL NOT reset it.

#### Scenario: No continuation is left
- **WHEN** a Job with a continuation count of 2 ends with no result, and ten rounds run
- **THEN** the item stays Blocked with `implement.stopped` as `job` and the API receives no Job create
- **AND** a comment `implement: retry` of the owner still clears the stop

#### Scenario: A new image at the limit
- **WHEN** the continuation count is at the limit and the template names a digest that differs from `implement.job_digest`
- **THEN** the rule `digest` clears the stop within its own limits, and `implement.continuations` is unchanged

#### Scenario: A count that is not a count
- **WHEN** `implement.continuations` holds `two`, `-1` or `1.5`
- **THEN** the rule `continue` does not clear the stop, the round does not fail, and a comment `implement: retry` still clears the stop

### Requirement: The comment of a continuation says how many are used
The comment of a continuation SHALL name the rule, the Job and the class, and SHALL say "continuation n of N". At the last continuation it SHALL also say "No continuation is left".

#### Scenario: The first continuation
- **WHEN** the rule `continue` clears a stop and `implement.continuations` is not set
- **THEN** `implement.continuations` is 1, the comment says "continuation 1 of 2", and the comment does not say "No continuation is left"

#### Scenario: The last continuation
- **WHEN** a Job with a continuation count of 1 ends with no result and its class has the action `retry`
- **THEN** the round records `implement.continuations` as 2, comments "continuation 2 of 2" and "No continuation is left", and makes a new Job

### Requirement: The report of a Job with no result says what the Service does next
The report of a Job with no result SHALL say that the Service starts a new Job when a retry can fix the class of the stop. It SHALL name the setting `roadmap.implement.continuations_per_item` and the comment `implement: retry`.

#### Scenario: A Job that failed
- **WHEN** the round reports a Job that ended Failed and left its item In Progress
- **THEN** the comment names the setting `roadmap.implement.continuations_per_item` and the comment `implement: retry`

### Requirement: Queued Workflow without a pod node stays
The Service SHALL skip deadline changes for a managed implement Workflow that has no Pod node. An implement Workflow that has a Pod node in any phase, including `Pending`, SHALL NOT be skipped.

#### Scenario: A queued Workflow waiting on the mutex
- **WHEN** The test `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round after the stall time for a Workflow with no nodes
- **THEN** the listed Workflow has `has_pod` false, and it has no `spec.shutdown` field and no `roadmap.devops-cli/stalled` annotation

### Requirement: Pending pod node marks a started Workflow
`ClusterJobs.list_workflows` SHALL set `has_pod` to true when the Workflow has a Pod node in phase `Pending`, and to false when it has no Pod node. A Pod node in any other phase SHALL also set `has_pod` to true. It SHALL set `pod_started` to the `startedAt` time of the newest Pod node, and to `None` when the Workflow has no Pod node.

#### Scenario: Workflow with a Pending pod node
- **WHEN** The test `test_list_workflows_sets_has_pod_for_any_pod_node` in `tests/k8s/test_k8s_cluster_job_api.py` lists a Workflow with a Pod node in phase `Pending` and a Workflow with no nodes
- **THEN** the listed Workflow with the Pending pod node has `has_pod` true and `pod_started` set to the `startedAt` time of the node, and the listed Workflow with no nodes has `has_pod` false and `pod_started` `None`

### Requirement: Stall ends a Workflow with a Pending pod
The Service SHALL end a managed implement Workflow whose newest step pod stays in phase `Pending` for `roadmap.implement.deadline_stall_seconds`, counted from the start of that Pod node.

#### Scenario: Pending pod reaches the stall time
- **WHEN** The test `test_the_report_of_a_stalled_workflow_with_a_pending_pod` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` creates a Workflow with a Pod node in phase `Pending`, writes no log line, and runs a round after the stall time from the start of the Pod node
- **THEN** the Workflow holds `spec.shutdown: Terminate` and the `roadmap.devops-cli/stalled` annotation with the silence seconds

### Requirement: The stall clock starts when the first pod node appears
The Service SHALL NOT end a managed implement Workflow for a silence that began before its newest Pod node started. A Workflow that waited on its item mutex or the `implement` semaphore for the stall time or more SHALL get the whole stall time for its first pod.

#### Scenario: A Workflow that queued past the stall time gets a new clock
- **WHEN** The test `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round after the stall time for a Workflow with no nodes, adds a Pod node in phase `Pending` that started at that time, runs a round, moves the clock by the stall time, and runs a round
- **THEN** the round that sees the new Pod node leaves `spec.shutdown` unset and sets no `roadmap.devops-cli/stalled` annotation, and the last round sets `spec.shutdown: Terminate` and the annotation with the stall time

### Requirement: A wait for the memory of another roadmap job is progress
An unschedulable pod of an implement Workflow waits for another roadmap job when a live pod of a stage, a fix-checks, an infra-apply or another implement unit is on the node of an earlier pod of the Workflow. Each round SHALL then keep its time as the last progress and SHALL NOT end the Workflow, so the wait uses no continuation of the item. After `roadmap.implement.deadline_stall_seconds` of wait, the Service SHALL count the wait as progress no more, so a pod that can never start ends too.

#### Scenario: Another roadmap job holds the memory
- **WHEN** The test `test_a_wait_for_the_memory_of_another_roadmap_job_keeps_the_workflow` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 1 second before the stall time, and a live pod of a stage, a fix-checks or another implement unit is on the node of `prepare`
- **THEN** the Workflow has no `spec.shutdown` field and no annotation `roadmap.devops-cli/stalled`

#### Scenario: The other roadmap job ends
- **WHEN** The test `test_the_ten_minutes_count_from_the_end_of_the_wait_for_another_roadmap_job` in the same file runs a round in the wait, removes the other pod, and runs a round 9 or 11 minutes later
- **THEN** the Workflow keeps running after 9 minutes, and has `spec.shutdown` `Terminate` after 11 minutes

#### Scenario: No large roadmap job is on the node
- **WHEN** The test `test_a_pod_that_no_roadmap_job_holds_back_ends_its_workflow` in the same file runs a round 11 minutes after the pod became unschedulable, and the other pod is on another node, ended, or is a review pod
- **THEN** the Workflow has `spec.shutdown` `Terminate` and the annotation `roadmap.devops-cli/unschedulable`

#### Scenario: A pod that can never start beside other jobs
- **WHEN** The test `test_a_pod_that_can_never_start_ends_while_other_roadmap_jobs_run_on_its_node` in the same file runs rounds while a live stage pod stays on the node
- **THEN** the Workflow has `spec.shutdown` `Terminate` and the annotation `roadmap.devops-cli/unschedulable` at most 25 minutes after the stall time

### Requirement: A refused patch stays an error of its item
When the API refuses the patch of the deadline, the shutdown or the annotations of one implement unit, the Service SHALL log a warning that names the item, the unit and the answer of the API. It SHALL go on with the other units and the other steps of the round, and SHALL NOT fail the row `implement`. The next round SHALL try the patch again.

#### Scenario: The API refuses the patch of one of two Workflows
- **WHEN** The test `test_a_refused_patch_of_one_workflow_does_not_stop_the_round_for_the_others` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round with 2 unschedulable Workflows, and the API answers the first patch with HTTP 403
- **THEN** the second Workflow has `spec.shutdown` `Terminate`, the round raises no error, and one warning holds the item number, the name of the first Workflow and `403`

### Requirement: A step pod that is not ready ends a Workflow
The Service SHALL end a managed implement Workflow with `spec.shutdown: Terminate` when a pod of it has not been in a ready state for more than 420 seconds, counted from the earliest `lastTransitionTime` of the pod conditions `PodScheduled`, `Initialized` and `Ready` whose status is not `True`. A pod in phase `Succeeded` or `Failed` SHALL NOT be counted.

#### Scenario: A pod that never becomes ready
- **WHEN** The test `test_a_pod_that_never_becomes_ready_ends_its_workflow_after_seven_minutes` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 8 minutes after the pod of a Workflow stopped being ready, with the pod placed by the scheduler, its condition `Ready` `False` since that time, and its `main` container waiting in `PodInitializing`
- **THEN** the Workflow holds `spec.shutdown: Terminate` and the annotation `roadmap.devops-cli/stalled`

#### Scenario: An unschedulable pod
- **WHEN** The test `test_an_unschedulable_pod_ends_its_workflow_after_seven_minutes` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 8 minutes after the pod of a Workflow became unschedulable
- **THEN** the Workflow holds `spec.shutdown: Terminate` and the annotation `roadmap.devops-cli/stalled`

#### Scenario: A pod not ready for less than the limit
- **WHEN** The test `test_a_pod_not_ready_for_less_than_the_limit_keeps_running` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 6 minutes after the pod of a Workflow stopped being ready
- **THEN** the Workflow has no `spec.shutdown` field and no annotation `roadmap.devops-cli/not-ready`

#### Scenario: A pod that is ready and writes no log
- **WHEN** The test `test_a_ready_pod_is_not_ended_by_the_not_ready_rule` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 8 minutes after a pod of a Workflow with the conditions `PodScheduled`, `Initialized` and `Ready` `True` started
- **THEN** the Workflow has no `spec.shutdown` field and no annotation `roadmap.devops-cli/not-ready`

#### Scenario: A pod that ended
- **WHEN** The test `test_an_ended_pod_is_not_counted_by_the_not_ready_rule` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 8 minutes after a pod of a Workflow ended in phase `Failed`
- **THEN** the Workflow has no `spec.shutdown` field and no annotation `roadmap.devops-cli/not-ready`

### Requirement: The not-ready mark names its case
The Service SHALL add the annotation `roadmap.devops-cli/stalled` to the Workflow that the not-ready rule ends, and SHALL add `roadmap.devops-cli/unschedulable` when the pod has `PodScheduled=False` with the reason `Unschedulable`, else `roadmap.devops-cli/not-ready`.

#### Scenario: The marks of an unschedulable pod
- **WHEN** The test `test_an_unschedulable_pod_ends_its_workflow_after_seven_minutes` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` lists the Workflow that the round ended
- **THEN** the Workflow holds `roadmap.devops-cli/unschedulable` and no `roadmap.devops-cli/not-ready` annotation

### Requirement: The not-ready mark holds the containers that were not ready
The value of `roadmap.devops-cli/not-ready` SHALL be the names of the containers of the pod that are not ready, each with the reason of its waiting state after a `:` when it has one, joined by `,`, the init containers first, and `true` when the pod names none. `JobPodSnapshot` SHALL hold the time that the pod stopped being ready and that list.

#### Scenario: The marks of a pod whose sidecar does not become ready
- **WHEN** The test `test_a_pod_whose_sidecar_never_becomes_ready_is_marked_not_ready` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 8 minutes after a pod of a Workflow stopped being ready, with the pod placed, its condition `Ready` `False`, its `gateway-proxy` sidecar waiting in `CrashLoopBackOff` and its `main` container waiting in `PodInitializing`
- **THEN** the Workflow holds `roadmap.devops-cli/not-ready` with the value `gateway-proxy:CrashLoopBackOff,main:PodInitializing` and no `roadmap.devops-cli/unschedulable` annotation
