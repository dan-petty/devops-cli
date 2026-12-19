## Purpose
A task run reads the project and writes only non-code project resources.

## ADDED Requirements

### Requirement: The task token set is small
The token set of a task run SHALL hold `contents: read`, `issues: write` and `pull_requests: write` and no other permission.

#### Scenario: The set is read
- **WHEN** the set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` is read
- **THEN** it holds exactly those three permissions

### Requirement: A task run pushes no file
A task run SHALL report as an issue or pull request comment, or as an object-store artifact (#10725), and SHALL NOT push a file.

#### Scenario: The token has no Contents write
- **WHEN** the set `CONST_GITHUB_APP_TASK_TOKEN_PERMISSIONS` is read
- **THEN** `contents` is `read`
