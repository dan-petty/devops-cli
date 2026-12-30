# Spec Delta

## ADDED Requirements

### Requirement: scan-commands-print-their-plan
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

### Requirement: ssh-commands-with-no-external-request
The commands `ssh audit`, `ssh generate`, `ssh list` and `ssh status` SHALL carry the `no-external-request` dry-run class. `ssh audit`, `ssh list` and `ssh status` SHALL run normally under `devops --dry-run`. `ssh generate` SHALL provide a local preview under `--dry-run` that writes no key.

#### Scenario: Dry run on ssh list
- **WHEN** user executes `devops --dry-run ssh list --key-dir <dir>` for a directory with one managed key
- **THEN** the command prints the table of the key, starts no process and sends no request

#### Scenario: Dry run on ssh generate
- **WHEN** user executes `devops ssh generate --key-dir <dir> --dry-run`
- **THEN** the output says which key file it would write, and neither the private key nor the public key exists afterwards

## REMOVED Requirements

### Requirement: scan-request-plans
**Reason**: One scenario asked that a removed command stays unknown. Click refuses each unknown command, so it finds no fault.
**Migration**: Replaced by "scan-commands-print-their-plan".

### Requirement: ssh-no-external-request
**Reason**: One scenario asked that a command has no `--dry-run` option. Click refuses each unknown option, so it finds no fault.
**Migration**: Replaced by "ssh-commands-with-no-external-request".
