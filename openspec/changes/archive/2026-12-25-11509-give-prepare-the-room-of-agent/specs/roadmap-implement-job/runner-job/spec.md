# Delta: runner-job

## MODIFIED Requirements

### Requirement: The Service gives the runner Job the row of its job type
The Service SHALL give the container `agent` of a runner Job the size of its job type, from the CronJob templates under `k8s/devops/runner-sizes/`. The Service SHALL NOT read the plan to size a Job. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` SHALL keep the small row of the template.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates an implement Job for a plan whose tasks name 3 files, and another round creates one for a plan whose tasks name 12 files
- **THEN** each Job requests and limits 4 CPU and 9Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: A Job of each job type
- **WHEN** the Service builds the Job of each of the job types that run in a runner Job
- **THEN** the implement, fix-checks and infra-apply Jobs request and limit 4 CPU and 9Gi, the docs-audit Job 3 CPU and 6Gi, the infra-plan and review Jobs 1 CPU and 1Gi, and the fix-conflict Job 1 CPU and 512Mi

#### Scenario: The row
- **WHEN** a test reads the resources of the row of the table
- **THEN** the limits of the row are equal to its requests

## ADDED Requirements

### Requirement: The pods of an implement Workflow ask for the same room
The container `agent` of WorkflowTemplate `roadmap-implement` SHALL have the CPU and the memory of the CronJob template `devops-cli-runner`, each limit equal to its request. The pod of `prepare` SHALL request the same CPU and memory as the pod of `agent` with its sidecar, because the claim `run` ties each later pod to the node of `prepare`.

#### Scenario: The size of the agent container
- **WHEN** `test_workflowtemplate_roadmap_implement_manifest_contract` reads `k8s/devops/workflowtemplate-roadmap-implement.yaml`
- **THEN** the container `agent` sets `requests.memory` and `limits.memory` to `9Gi`

#### Scenario: A node with too little room for the agent pod
- **WHEN** a test compares the sum of the requests of the pod `prepare` with the sum of the requests of the pod `agent`, native sidecars included
- **THEN** the CPU and the memory are equal, so the scheduler puts `prepare` only on a node that has room for `agent`

#### Scenario: One pod gets another size
- **WHEN** a change gives `agent` or its sidecar another request and leaves `prepare` as it is
- **THEN** the test `test_the_prepare_pod_of_an_implement_workflow_asks_for_the_room_of_the_agent_pod` fails

## REMOVED Requirements

### Requirement: The size table cites its measurements
**Reason**: The table `RUNNER_SIZES` is gone since #10536. "A measured job type has the peak plus 50 % as its memory" gives a stricter bound: the peak is at most 67 % of the memory.
**Migration**: `docs/CLUSTER.md` (Size) and the comment of the CronJob template name the measured pods and their highest working set.

### Requirement: The admission policy admits each row of the ladder and no other size
**Reason**: "CronJob templates and admission policy stay aligned" of `runner-job-sizes` holds the same rule. The scenario "The size that a 30-day peak rules out" uses 30 days, and the owner rule uses 7 days.
**Migration**: None. The tests of the size rule stay.

### Requirement: Implement WorkflowTemplate agent memory
**Reason**: "The pods of an implement Workflow ask for the same room" replaces it.
**Migration**: None.
