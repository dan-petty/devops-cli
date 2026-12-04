## MODIFIED Requirements

### Requirement: The Service gives the runner Job one row of resources
The Service SHALL give the container `agent` of a runner Job the one row of the table `RUNNER_SIZES`: CPU 4 and memory 12Gi. The Service SHALL NOT read the plan to size a Job. The CPU limit SHALL equal the CPU request, and the memory limit SHALL equal the memory request. `prepare` and `publish` SHALL keep the small row of the template, and the other values of the template SHALL stay.

#### Scenario: A plan with few files and a plan with many
- **WHEN** a round creates a Job for a plan whose tasks name 3 files, and another round creates a Job for a plan whose tasks name 12 files
- **THEN** each Job requests and limits 4 CPU and 12Gi, and each keeps the `ephemeral-storage` of the template

#### Scenario: The row
- **WHEN** a test reads the resources of the row of the table
- **THEN** the limits of the row are equal to its requests
