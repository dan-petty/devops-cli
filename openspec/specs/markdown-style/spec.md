# markdown-style Specification

## Purpose

The Markdown of the repository follows the table and heading rules of the design spec, checked by one linter.

## Requirements

### Requirement: One Markdown linter and config
The repository SHALL check Markdown with rumdl and `.rumdl.toml`, with the rules MD003, MD045, MD055, MD056, MD058, MD060 and MD063 on.

#### Scenario: The Markdown check passes
- **WHEN** `uv run pre-commit run rumdl-check --all-files` runs
- **THEN** the command exits 0.

### Requirement: The generator follows the table rules
`devops docs generate` SHALL write the delimiter row of a table as `| :--- |`, write `-` for no value, and write `Yes` for a secret.

#### Scenario: The generated documents are current
- **WHEN** `uv run devops docs check` runs
- **THEN** the command exits 0.

### Requirement: One check table
The evidence comment and the monitor table of `devops pr` SHALL have the columns Check, Result and Link.

#### Scenario: The evidence header
- **WHEN** a test builds the evidence comment
- **THEN** the comment holds `| Check | Result | Link |`.
