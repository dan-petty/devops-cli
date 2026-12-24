## MODIFIED Requirements

### Requirement: The stall clock starts when the first pod node appears
The Service SHALL NOT end a managed implement Workflow for a silence that began before its newest Pod node started. A Workflow that waited on its item mutex or the `implement` semaphore for the stall time or more SHALL get the whole stall time for its first pod.

#### Scenario: A Workflow that queued past the stall time gets a new clock
- **WHEN** The test `test_a_workflow_queued_past_the_stall_time_is_not_stalled_when_its_pod_starts` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round after the stall time for a Workflow with no nodes, adds a Pod node in phase `Pending` that started at that time, runs a round, moves the clock by the stall time, and runs a round
- **THEN** the round that sees the new Pod node leaves `spec.shutdown` unset and sets no `roadmap.devops-cli/stalled` annotation, and the last round sets `spec.shutdown: Terminate` and the annotation with the stall time

## ADDED Requirements

### Requirement: A refused patch stays an error of its item
When the API refuses the patch of the deadline, the shutdown or the annotations of one implement unit, the Service SHALL log a warning that names the item, the unit and the answer of the API. It SHALL go on with the other units and the other steps of the round, and SHALL NOT fail the row `implement`. The next round SHALL try the patch again.

#### Scenario: The API refuses the patch of one of two Workflows
- **WHEN** The test `test_a_refused_patch_of_one_workflow_does_not_stop_the_round_for_the_others` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round with 2 unschedulable Workflows, and the API answers the first patch with HTTP 403
- **THEN** the second Workflow has `spec.shutdown` `Terminate`, the round raises no error, and one warning holds the item number, the name of the first Workflow and `403`
