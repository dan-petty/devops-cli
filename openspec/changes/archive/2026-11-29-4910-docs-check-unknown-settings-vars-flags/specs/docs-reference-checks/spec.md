# docs-reference-checks Specification

## Purpose

Validate `DEVOPS_CLI_*` environment variables, dotted `Settings` keys, and `devops` CLI flags in hand-written documentation against live code oracles during `devops docs check` (#4910).

## ADDED Requirements

### Requirement: Unknown environment variable
The docs check SHALL report a finding for each `DEVOPS_CLI_*` variable referenced in a hand-written document outside placeholders and shell-variable forms when neither `get_all_env_var_specs()`, `keyring_names()`, nor `CONST_DOCS_RUNTIME_ENV_VARS` holds it.

#### Scenario: Unknown variable fails the check
- **WHEN** a hand-written document names `DEVOPS_CLI_NOT_A_SETTING` in a code span or fence
- **THEN** `check_documented_env_vars` returns a finding naming `<path>:<line>` and `DocGenerator.check_docs` fails

### Requirement: Unknown setting key
The docs check MUST resolve dotted keys whose root matches a top-level field of `Settings` in inline code spans and `config.yaml` fences against `Settings` and `secret_keys()`, reporting a finding when no field, property, mapping entry, or credential exists on that path.

#### Scenario: Unknown setting key fails the check
- **WHEN** a `config.yaml` fence or code span names `ai.not_a_setting`
- **THEN** `check_documented_settings` returns a finding naming `<path>:<line>` and `DocGenerator.check_docs` fails

#### Scenario: Domain or non-setting token is ignored
- **WHEN** a hand-written document names `example.com` in a code span
- **THEN** `check_documented_settings` returns no finding for `example.com`

### Requirement: Flag of another command
The docs check MUST report a finding for each standalone `--flag` code span in a table row or single-tool `devops` clause that names a `devops` command when the resolved Typer command tree has no such option, while skipping flags on lines with no `devops` command.

#### Scenario: Unknown flag on table row fails the check
- **WHEN** a table row names `devops docs check` and `--not-a-flag`
- **THEN** `check_documented_flags` returns a finding at that row and `DocGenerator.check_docs` fails

#### Scenario: Flag without a command is skipped
- **WHEN** a prose line names `--help` and no `devops` command
- **THEN** `check_documented_flags` returns no finding for that line
