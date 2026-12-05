## MODIFIED Requirements

### Requirement: Store command documentation
The generated CLI reference and `docs/commands/store.md` MUST list each `devops store` subcommand and its purpose.

#### Scenario: Generated docs
- **WHEN** A user runs `uv run devops docs check`.
- **THEN** The docs check passes and the generated reference and `docs/commands/store.md` list one row for each of the seven subcommands.

### Requirement: boto3 pin
The project MUST pin boto3 to one exact version, resolve that version in the lockfile, and take the newest release that passes the tests with no minimum release age.

#### Scenario: Dependency pin
- **WHEN** A user runs `uv run pre-commit run uv-lock-check --hook-stage manual --all-files` and `uv run pre-commit run deptry --hook-stage manual --all-files`.
- **THEN** The lockfile and dependency checks pass.
