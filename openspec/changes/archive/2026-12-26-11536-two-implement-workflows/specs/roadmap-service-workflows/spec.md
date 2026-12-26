## REMOVED Requirements

### Requirement: The limits ConfigMap holds the lanes
**Reason**: The lane `implement` has 2 slots, so a second implement Workflow does not wait with no pod.
**Migration**: The requirement "The limits ConfigMap holds the slots of each lane" replaces it. The test `test_the_implement_and_the_stage_workflows_each_queue_in_a_lane_of_one` becomes `test_the_implement_and_the_stage_workflows_queue_in_lanes_of_two_and_one`.

## ADDED Requirements

### Requirement: The limits ConfigMap holds the slots of each lane
ConfigMap `roadmap-limits` SHALL hold `agent` 1, `implement` 2, `refine` 2, `research` 1, `steward` 1, `task` 1 and `triage` 1. WorkflowTemplate `roadmap-stage` SHALL take the semaphore key `agent`, and WorkflowTemplate `roadmap-implement` SHALL take the key `implement`. A WorkflowTemplate SHALL take at most one semaphore key, because Argo stops each other Workflow that needs one of the keys of a Workflow that waits for two.

#### Scenario: The keys after the release
- **WHEN** after the release, `kubectl get configmap roadmap-limits -n devops -o jsonpath='{.data}'` runs
- **THEN** it shows `agent` 1, `implement` 2, `refine` 2, `research` 1, `steward` 1, `task` 1 and `triage` 1

#### Scenario: The implement and the stage lanes are apart
- **WHEN** the test `test_the_implement_and_the_stage_workflows_queue_in_lanes_of_two_and_one` in `tests/k8s/test_k8s_cluster_job.py` reads the templates and the ConfigMap
- **THEN** `roadmap-implement` takes only `implement`, `roadmap-stage` takes only `agent`, the key `implement` is 2, the key `agent` is 1, and each key of the ConfigMap has a template that takes it

#### Scenario: Two implement Workflows run at the same time
- **WHEN** after the release, an implement Workflow of one repository runs, the Service creates one of another repository, and a node has room
- **THEN** both Workflows have a running pod at the same time

#### Scenario: A third implement Workflow waits with no pod
- **WHEN** after the release, two implement Workflows run and the Service creates a third one
- **THEN** the third Workflow is `Pending` with no pod until one of the first two ends, and a stage Workflow can start in that time
