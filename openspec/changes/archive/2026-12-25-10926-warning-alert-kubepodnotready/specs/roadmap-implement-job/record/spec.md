## ADDED Requirements

### Requirement: A Workflow ended for a pod that was not ready records ci_infra
A round SHALL record the failure class `ci_infra` (action `retry`) for an implement Workflow that ended with the annotation `roadmap.devops-cli/not-ready`, and not the class `timeout` of a stall. The comment of that run SHALL name the containers in the value of that annotation, which are the containers of the pod that were not ready.

#### Scenario: A pod whose sidecar never became ready
- **WHEN** The test `test_a_workflow_that_ended_for_a_pod_that_was_not_ready_records_ci_infra` in `tests/roadmap/implement/test_roadmap_implement_submit.py` reports a Workflow that ended with the annotations `roadmap.devops-cli/stalled` and `roadmap.devops-cli/not-ready` of the value `gateway-proxy:CrashLoopBackOff,main:PodInitializing`
- **THEN** the item records `implement.failure` as `ci_infra`, the failures counter counts `ci_infra` and not `timeout`, and the comment names `gateway-proxy:CrashLoopBackOff` and `main:PodInitializing`
