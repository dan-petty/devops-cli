## REMOVED Requirements

### Requirement: Unschedulable pod ends a Workflow
**Reason**: A pod that the scheduler left `Unschedulable` is one case of a pod that is not in a ready state. The rule "A step pod that is not ready ends a Workflow" ends the Workflow for every such case, at 420 seconds instead of 600.
**Migration**: The annotation `roadmap.devops-cli/unschedulable`, the class `unschedulable` and the action `retry` stay. The constant `CONST_ROADMAP_IMPLEMENT_UNSCHEDULABLE_SECONDS` becomes `CONST_ROADMAP_IMPLEMENT_NOT_READY_SECONDS`, with its entry in `tests/roadmap/test_roadmap_limit_classes.py`. The test `test_an_unschedulable_pod_ends_its_workflow_after_ten_minutes` becomes `test_an_unschedulable_pod_ends_its_workflow_after_seven_minutes`, and `test_a_pending_pod_that_the_scheduler_placed_keeps_running` becomes `test_a_pod_not_ready_for_less_than_the_limit_keeps_running`.

## ADDED Requirements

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
