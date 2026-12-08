## MODIFIED Requirements

### Requirement: Zero sample before first increment
A devops process in a cluster pod SHALL emit a zero sample of `devops_cli_command_total` for each label set before the first count of that label set, and `prime_counter` SHALL emit a zero sample for each label set that its caller gives it before the first increment of that label set.

#### Scenario: A cluster pod counts its first command
- **WHEN** a test sets `KUBERNETES_SERVICE_HOST`, counts the command `roadmap` with the status `ok` through the command-count helper of `src/devops_cli/main.py`, and reads the points of a fake collector
- **THEN** the points of `devops_cli_command_total` hold the value 0 for the labels `command="roadmap"` and `status="ok"` before the value 1 of those labels

#### Scenario: A second used label set gets its zero sample
- **WHEN** a test sets `KUBERNETES_SERVICE_HOST`, counts the command `roadmap` with the status `ok` through the helper, then counts the command `roadmap` with the status `error` through the helper, and reads the points of the fake collector
- **THEN** the points of `devops_cli_command_total` hold four points: one value 0 before one value 1 for each of the two label sets

#### Scenario: Fake exporter sees the zero sample first
- **WHEN** a test starts a runner Job counter with two known label sets and adds the first increment to each
- **THEN** the fake exporter records a zero sample for each label set before its first increment sample

### Requirement: No zero sample for an unused label set
A devops process MUST NOT emit a zero sample of `devops_cli_command_total` for a label set that it does not count, and MUST NOT emit one outside a cluster pod.

#### Scenario: Unused label set stays absent
- **WHEN** a test starts a runner Job with no known label set for a counter
- **THEN** the fake exporter records no zero sample for that counter

#### Scenario: A command on a workstation writes no zero sample
- **WHEN** a test removes `KUBERNETES_SERVICE_HOST`, counts the command `roadmap` with the status `ok` through the helper, and reads the points of a fake collector
- **THEN** the points of `devops_cli_command_total` hold one point, with the value 1 for the labels `command="roadmap"` and `status="ok"`, and no point with the value 0
