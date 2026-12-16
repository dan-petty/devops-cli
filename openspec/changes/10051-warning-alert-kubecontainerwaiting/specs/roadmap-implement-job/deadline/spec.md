# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Queued implement Workflows are not stalled while waiting for synchronization`
- TO: `### Requirement: Queued Workflow without a pod node stays`

## MODIFIED Requirements

### Requirement: Queued Workflow without a pod node stays
The Service SHALL skip deadline changes for a managed implement Workflow that has no Pod node. An implement Workflow that has a Pod node in any phase, including `Pending`, SHALL NOT be skipped.

#### Scenario: A queued Workflow waiting on the mutex
- **WHEN** The test `test_queued_implement_workflow_waiting_for_mutex_is_not_stalled` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` runs a round after the stall time for a Workflow with no nodes
- **THEN** the Workflow has `has_pod` false, no `spec.shutdown` field and no `roadmap.devops-cli/stalled` annotation

## ADDED Requirements

### Requirement: Pending pod node marks a started Workflow
`ClusterJobs.list_workflows` SHALL set `has_pod` to true when the Workflow has a Pod node in phase `Pending`, and to false when it has no Pod node. A Pod node in any other phase SHALL also set `has_pod` to true.

#### Scenario: Workflow with a Pending pod node
- **WHEN** The test `test_list_workflows_sets_has_pod_for_any_pod_node` in `tests/k8s/test_k8s_cluster_job_api.py` lists a Workflow with a Pod node in phase `Pending` and a Workflow with no nodes
- **THEN** the listed Workflow with the Pending pod node has `has_pod` true, and the listed Workflow with no nodes has `has_pod` false

### Requirement: Stall ends a Workflow with a Pending pod
The Service SHALL end a managed implement Workflow whose step pod stays in phase `Pending` for `roadmap.implement.deadline_stall_seconds`.

#### Scenario: Pending pod reaches the stall time
- **WHEN** The test `test_the_report_of_a_stalled_workflow_with_a_pending_pod` in `tests/roadmap/implement/test_roadmap_implement_deadline.py` creates a Workflow with a Pod node in phase `Pending`, writes no log line, and runs a round after the stall time
- **THEN** the Workflow holds `spec.shutdown: Terminate` and the `roadmap.devops-cli/stalled` annotation with the silence seconds
