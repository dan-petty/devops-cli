## MODIFIED Requirements

### Requirement: scan-commands-print-their-plan
Five commands in `scan` SHALL carry the `request-plan` dry-run class: `scan` (callback), `scan agents`, `scan trivy`, `scan report`, and `scan sast`.
Under dry run, each command SHALL make zero external requests, execute zero subprocesses, and output its planned requests.

#### Scenario: Dry run on scan trivy
- **WHEN** user executes `devops scan trivy --dry-run`
- **THEN** the command prints planned Trivy scan requests and starts no process

#### Scenario: Dry run on scan sast
- **WHEN** user executes `devops scan sast --dry-run`
- **THEN** the command prints planned Semgrep scan requests and starts no process

#### Scenario: Dry run on scan report
- **WHEN** user executes `devops scan report --dry-run`
- **THEN** the command prints planned scanner suite requests and starts no process

#### Scenario: Dry run on scan agents
- **WHEN** user executes `devops scan agents example/open --dry-run`
- **THEN** the command prints the planned reads of GitHub and sends none
