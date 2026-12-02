## ADDED Requirements

### Requirement: The implement job sends the seconds of its publish
The implement job SHALL send one sample of `devops_cli_roadmap_step_seconds` with the attributes `repo`, `row` `implement`, `step` `publish` and `result` for each publish of a branch: the push and the draft pull request. The `result` SHALL be `error` when the step raised an error, else `ok`. A stop SHALL send no sample.

#### Scenario: A run sends one sample
- **WHEN** a test runs the implement job over a Staged item and over a Planned item
- **THEN** the histogram holds one `publish` sample for each run with `row` `implement` and `result` `ok`

## REMOVED Requirements

### Requirement: The publish sample excludes the checks and the push of a stop
**Reason**: The Job checks the work of the agent with the hooks of the repository only (#8040).
**Migration**: None.

### Requirement: The implement job sends the seconds of its checks and its publish
**Reason**: The implement job times its publish only (#8040).
**Migration**: None.
