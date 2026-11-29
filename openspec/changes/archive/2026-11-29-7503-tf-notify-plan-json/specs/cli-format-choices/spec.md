## REMOVED Requirements

### Requirement: Eight commands name no csv
**Reason**: `devops tf notify-plan` has been removed (#7503), leaving seven `--format`-enabled commands in `src/devops_cli/commands/tf.py` and `src/devops_cli/commands/status_cmd.py`.
**Migration**: Cover `devops tf lint --help` and `devops status --help` instead.

## ADDED Requirements

### Requirement: Seven remaining commands name no csv
The seven commands in `src/devops_cli/commands/tf.py` and `src/devops_cli/commands/status_cmd.py` SHALL show only accepted serialization values in `--format` help.

#### Scenario: The help of tf lint and of status names no csv
- **WHEN** `CliRunner` invokes `devops tf lint --help` and `devops status --help`
- **THEN** both outputs include `json|table|yaml|yml` and neither includes `csv`
