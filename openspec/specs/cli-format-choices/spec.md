# cli-format-choices Specification

## Purpose

Requires every CLI `--format` option to declare a `StrEnum` of its accepted values so help text matches validation and invalid format values fail as Click usage errors with exit status 2.

## Requirements

### Requirement: Shared serialization format enum
The CLI MUST define the serialization output formats once as a `StrEnum` in `src/devops_cli/output/serialization.py` whose values are `json`, `table`, `yaml`, and `yml`.

#### Scenario: The enum holds the constant values and the yml alias
- **WHEN** a test imports `SerializationFormat` from `src/devops_cli/output/serialization.py`
- **THEN** its values equal `CONST_OUTPUT_FORMATS | {"yml"}`

### Requirement: Every format option is a choice
Every `--format` option of the CLI MUST take a `StrEnum` whose choices are the formats that its command accepts, not a plain `str`, and no `--format` help MAY claim `csv`.

#### Scenario: No format option stays a plain string
- **WHEN** a test walks every command of the root CLI and inspects each `--format` option
- **THEN** each `--format` option has a non-empty `Enum` annotation and no `--format` option help contains `csv`

### Requirement: A wrong value exits 2 and matches case-insensitively
A `--format` value outside a command's choices MUST exit 2 as a usage error without reaching `normalize_format` or manual `Unsupported format` checks, and uppercase values MUST be accepted case-insensitively.

#### Scenario: Uppercase format succeeds and invalid format exits 2
- **WHEN** `CliRunner` invokes `devops tf lint --format JSON --dry-run` and `devops gh rate-limit --format jsno` *(example)*
- **THEN** `--format JSON` exits 0 and `--format jsno` exits 2 with accepted choices and no `Unsupported format` or `Unknown output format`

### Requirement: Seven remaining commands name no csv
The seven commands in `src/devops_cli/commands/tf.py` and `src/devops_cli/commands/status_cmd.py` SHALL show only accepted serialization values in `--format` help.

#### Scenario: The help of tf lint and of status names no csv
- **WHEN** `CliRunner` invokes `devops tf lint --help` and `devops status --help`
- **THEN** both outputs include `json|table|yaml|yml` and neither includes `csv`
