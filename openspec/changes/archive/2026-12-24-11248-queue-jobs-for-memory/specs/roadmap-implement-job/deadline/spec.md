## MODIFIED Requirements

### Requirement: The stall clock starts when the first pod node appears
The Service SHALL NOT end a managed implement Workflow for a silence that began before its newest Pod node started. A Workflow that waited on its item mutex or the `implement` semaphore for the stall time or more SHALL get the whole stall time for its first pod.

#### Scenario: A Workflow that queued past the stall time gets a new clock
- **WHEN** The test `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round after the stall time for a Workflow with no nodes, adds a Pod node in phase `Pending` that started at that time, runs a round, moves the clock by the stall time, and runs a round
- **THEN** the round that sees the new Pod node leaves `spec.shutdown` unset and sets no `roadmap.devops-cli/stalled` annotation, and the last round sets `spec.shutdown: Terminate` and the annotation with the stall time

### Requirement: Unschedulable pod ends a Workflow
The Service SHALL end a managed implement Workflow with `spec.shutdown: Terminate` when a pod of it has had the condition `PodScheduled=False` with the reason `Unschedulable` for more than 600 seconds, and SHALL mark it as it marks a stall. A Pending pod that the scheduler placed, or that has been Pending for less than 600 seconds, SHALL keep running. The 600 seconds SHALL count from the last round that counted a wait for the memory of another roadmap job as progress.

#### Scenario: Pod unschedulable for 11 minutes
- **WHEN** The test `test_an_unschedulable_pod_ends_its_workflow_after_ten_minutes` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 11 minutes after the pod became unschedulable
- **THEN** the Workflow has `spec.shutdown` `Terminate` and the annotation `roadmap.devops-cli/stalled`

#### Scenario: Pod Pending but placed
- **WHEN** The test `test_a_pending_pod_that_the_scheduler_placed_keeps_running` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 11 minutes after a pod started and pulls its image
- **THEN** the Workflow has no `spec.shutdown` field

## ADDED Requirements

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
