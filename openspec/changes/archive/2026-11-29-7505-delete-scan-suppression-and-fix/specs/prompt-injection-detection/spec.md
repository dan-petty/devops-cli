## MODIFIED Requirements

### Requirement: CLI scan injection command execution
The system SHALL provide a `devops scan injection` command that scans targets, generates SARIF reports, and enforces severity failure thresholds.

#### Scenario: Running scan injection with SARIF output
- **WHEN** `devops scan injection` is executed with `--sarif`
- **THEN** findings are written to the specified SARIF file with corresponding rule descriptors

#### Scenario: Failing on injection findings
- **WHEN** `devops scan injection` detects findings that match or exceed the `--fail-on` threshold
- **THEN** the command exits with non-zero status
