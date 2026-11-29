## MODIFIED Requirements

### Requirement: scan-request-plans
Four commands in `scan` SHALL carry the `request-plan` dry-run class: `scan` (callback), `scan trivy`, `scan report`, and `scan sast`.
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

#### Scenario: Dry run on scan fix
- **WHEN** user executes `devops scan fix --dry-run`
- **THEN** the CLI exits non-zero as an unknown subcommand because `devops scan fix` was removed (#7505)
