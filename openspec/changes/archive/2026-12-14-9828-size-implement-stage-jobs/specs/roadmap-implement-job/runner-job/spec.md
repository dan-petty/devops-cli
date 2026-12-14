## MODIFIED Requirements

### Requirement: The Service gives the runner Job the row of its job type
The Service SHALL give the container `agent` of a runner Job the row of its job type in the ladder `RUNNER_SIZES`. The Service SHALL NOT read the plan to size a Job. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` SHALL keep the small row of the template.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates an implement Job for a plan whose tasks name 3 files, and another round creates one for a plan whose tasks name 12 files
- **THEN** each Job requests and limits 4 CPU and 23Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: A Job of each job type
- **WHEN** the Service builds the Job of each of the job types that run in a runner Job
- **THEN** the implement, fix-checks, infra-plan and infra-apply Jobs request and limit 4 CPU and 23Gi, the docs-audit Job 3 CPU and 6Gi, and the fix-conflict Job 1 CPU and 512Mi

#### Scenario: The row
- **WHEN** a test reads the resources of the row of the table
- **THEN** the limits of the row are equal to its requests

### Requirement: The size table cites its measurements
Each row of `RUNNER_SIZES` SHALL name the measured Job sample and its peak memory, and the peak SHALL be at most 80 % of the memory of the row, the room of T1 in the Kubernetes guideline.

#### Scenario: The rows
- **WHEN** a test reads the table
- **THEN** each row has a sample name and a peak, and its peak is at most 80 % of its memory

#### Scenario: The first row is an exception to T1
- **WHEN** the 7-day peak of the implement Job is checked against the first row of `RUNNER_SIZES`
- **THEN** it is 15,438 MiB, which is at most 80 % of 23Gi, so T1 is met for the first row with no exception

## ADDED Requirements

### Requirement: Implement WorkflowTemplate agent memory
The `agent` container of `WorkflowTemplate` `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL set a 23Gi memory request and a 23Gi memory limit.

#### Scenario: Implement WorkflowTemplate memory equals 23Gi
- **WHEN** a test reads `k8s/devops/workflowtemplate-roadmap-implement.yaml`
- **THEN** the `agent` container sets both `requests.memory` and `limits.memory` to `23Gi`
