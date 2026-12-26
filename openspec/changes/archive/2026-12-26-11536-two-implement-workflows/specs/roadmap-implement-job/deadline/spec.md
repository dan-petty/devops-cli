## ADDED Requirements

### Requirement: The first pod waits for a roadmap job on any node
An unschedulable first pod of an implement Workflow has no node of an earlier pod. The Service SHALL count its wait as progress while a live pod of a stage, a fix-checks, an infra-apply or another implement unit is on any node, with the limits of the requirement "A wait for the memory of another roadmap job is progress".

#### Scenario: The first pod waits for the other implement Workflow
- **WHEN** The test `test_the_first_pod_waits_for_the_memory_of_the_other_implement_workflow` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 1 second before the stall time, and a live pod of another implement unit is on a node
- **THEN** the Workflow has no `spec.shutdown` field and no annotation `roadmap.devops-cli/stalled`

#### Scenario: No large roadmap job runs
- **WHEN** The test `test_a_pod_that_no_roadmap_job_holds_back_ends_its_workflow` in the same file runs a round 11 minutes after the first pod became unschedulable, and the other pod ended or is a review pod
- **THEN** the Workflow has `spec.shutdown` `Terminate` and the annotation `roadmap.devops-cli/unschedulable`

#### Scenario: A first pod that can never start
- **WHEN** The test `test_a_pod_that_can_never_start_ends_while_other_roadmap_jobs_run_on_its_node` in the same file runs rounds for a first pod while a live stage pod stays on a node
- **THEN** the Workflow has `spec.shutdown` `Terminate` and the annotation `roadmap.devops-cli/unschedulable` at most 25 minutes after the stall time
