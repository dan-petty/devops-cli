# Spec Delta

## ADDED Requirements

### Requirement: Refuse a missing new import path
`devops devcontainer import-state <archive>` SHALL exit 1, name the path, and write no file when a `--map` new path is not an existing directory on the workstation.

#### Scenario: Real import with a missing new path
- **WHEN** a test runs `devops devcontainer import-state <archive> --map /workspaces/app=/workspaces/missing` with an archive that holds notes for `/workspaces/app`
- **AND** `/workspaces/missing` is no directory on the workstation
- **THEN** the command exits 1, names `/workspaces/missing`, and writes no file

### Requirement: Refuse a missing new path in a dry run
A dry run SHALL apply the same new-path validation as a real import.

#### Scenario: Dry run with a missing new path
- **WHEN** a test runs `devops devcontainer import-state <archive> --map /workspaces/app=/workspaces/missing --dry-run`
- **AND** `/workspaces/missing` is no directory on the workstation
- **THEN** the command exits 1, names `/workspaces/missing`, and writes no file

### Requirement: Name each memory folder that receives files
The non-JSON output of an import and a dry run SHALL name each Claude Code and Kilo memory folder that receives at least one planned file.

#### Scenario: Import output lists target memory folders
- **WHEN** a test runs an import and a dry run without `--json` for an archive whose moved notes go to a Claude Code memory folder and a Kilo memory folder
- **THEN** each output names both target memory folders
