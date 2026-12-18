## ADDED Requirements

### Requirement: Unschedulable pod ends a Workflow
The Service SHALL end a managed implement Workflow with `spec.shutdown: Terminate` when a pod of it has had the condition `PodScheduled=False` with the reason `Unschedulable` for more than 600 seconds, and SHALL mark it as it marks a stall. A Pending pod that the scheduler placed, or that has been Pending for less than 600 seconds, SHALL keep running.

#### Scenario: Pod unschedulable for 11 minutes
- **WHEN** The test `test_an_unschedulable_pod_ends_its_workflow_after_ten_minutes` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 11 minutes after the pod became unschedulable
- **THEN** the Workflow has `spec.shutdown` `Terminate` and the annotation `roadmap.devops-cli/stalled`

#### Scenario: Pod Pending but placed
- **WHEN** The test `test_a_pending_pod_that_the_scheduler_placed_keeps_running` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round 11 minutes after a pod started and pulls its image
- **THEN** the Workflow has no `spec.shutdown` field
