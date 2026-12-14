## RENAMED Requirements

- FROM: `### Requirement: The Service gives the runner Job one row of resources`
- TO: `### Requirement: The Service gives the runner Job the row of its job type`

## MODIFIED Requirements

### Requirement: The Service gives the runner Job the row of its job type
The Service SHALL give the container `agent` of a runner Job the row of its job type in the ladder `RUNNER_SIZES`. The Service SHALL NOT read the plan to size a Job. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` SHALL keep the small row of the template.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates an implement Job for a plan whose tasks name 3 files, and another round creates one for a plan whose tasks name 12 files
- **THEN** each Job requests and limits 4 CPU and 16Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: A Job of each job type
- **WHEN** the Service builds the Job of each of the job types that run in a runner Job
- **THEN** the implement, fix-checks, infra-plan and infra-apply Jobs request and limit 4 CPU and 16Gi, the docs-audit Job 3 CPU and 6Gi, and the fix-conflict Job 1 CPU and 512Mi

#### Scenario: The row
- **WHEN** a test reads the resources of the row of the table
- **THEN** the limits of the row are equal to its requests

### Requirement: The size table cites its measurements
Each row of `RUNNER_SIZES` SHALL name the measured Job sample and its peak memory, and the peak SHALL be at most 80 % of the memory of the row, the room of T1 in the Kubernetes guideline. The first row is a known exception.

#### Scenario: The rows
- **WHEN** a test reads the table
- **THEN** each row has a sample name and a peak, and its peak is at most 80 % of its memory

#### Scenario: The first row is an exception to T1
- **WHEN** the 7-day peak of the implement Job is read
- **THEN** it is 15,438 MiB, which is 94 % of 16Gi, so T1 is not met for the first row
- **AND** the recorded sample of the row is the 11,217 MiB of the pods that the kernel killed at 11Gi, which the test of the 80 % room accepts
- **AND** issue #9828 covers a size above 16Gi

## ADDED Requirements

### Requirement: A measured job type has the peak plus 50 % as its memory
The memory of the row of a job type that a measurement sizes SHALL be the highest working set of the container `agent` over 7 days plus 50 %, rounded up to a whole GiB, or to 512 MiB under 1 GiB. The memory limit SHALL equal the request. A job type with no measurement SHALL keep the first row.

#### Scenario: The rows of the measured job types
- **WHEN** a test reads the peak of each row of a measured job type
- **THEN** the memory of the row is at least 1.5 times the peak, and less than 1.5 times the peak plus 1 GiB

### Requirement: The admission policy admits each row of the ladder and no other size
The policy `roadmap-service-jobs` SHALL admit the CPU and the memory of `agent` only when they are a row of `RUNNER_SIZES`, each limit equal to its request, and the worker count equal to the CPU limit.

#### Scenario: The Job of each job type
- **WHEN** a test evaluates the size rule of the policy for the Job that the builder makes for each runner job type
- **THEN** the rule admits each Job

#### Scenario: A size that is not on the ladder
- **WHEN** a test evaluates the size rule for every pair of 5 CPU values and 10 memory values
- **THEN** the rule admits exactly the pairs of the rows of the ladder

#### Scenario: The size that a 30-day peak rules out
- **WHEN** a test evaluates the size rule for 4 CPU with 10Gi
- **THEN** the rule refuses it, because 1 of 38 fix-checks pods reached 14,572 MiB over 30 days
