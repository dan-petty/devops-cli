## MODIFIED Requirements

### Requirement: The Service sizes the runner Job from the plan
The Service SHALL choose the CPU and the memory of the container `agent` of a runner Job from the table `RUNNER_SIZES` by the number of files that the plan names: the small row (CPU 2, memory 5Gi) for at most 10 files, and the large row (CPU 4, memory 11Gi) for more. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` SHALL keep the small row of the template, and the other values of the template SHALL stay.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates a Job for a plan whose tasks name 3 files, and another round creates a Job for a plan whose tasks name 12 files
- **THEN** the first Job requests and limits 2 CPU and 5Gi, the second requests and limits 4 CPU and 11Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: Every row
- **WHEN** a test reads the resources of each row of the table
- **THEN** the limits of each row are equal to its requests
