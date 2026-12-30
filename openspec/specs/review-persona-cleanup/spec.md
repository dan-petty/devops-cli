# review-persona-cleanup Specification

## Purpose

Ensure that the review schemas, the panels and the hints of the CLI show the producer of a finding, and that an old record with the key `persona` still loads.

## Requirements

### Requirement: Review CLI output and corpus hints use producer labels without removed flags
`_build_finding_panel_lines` and finding tables in `src/devops_cli/commands/review.py` SHALL display `Producer:` / `Producer` instead of `Persona:` / `Persona`, and `corpus generate` SHALL suggest `devops review path <dir>` without `--all`.

#### Scenario: Rendering a finding panel and generating a corpus command
- **WHEN** `_build_finding_panel_lines` formats a finding with `producer="security"` and `corpus generate` prints its review hint
- **THEN** the panel displays `Producer:` without `Persona:` and the suggested command omits `--all`

### Requirement: The review schemas show each field and read the old key persona
`Finding` and `ReviewResult` SHALL NOT use `SkipJsonSchema`, so the JSON schema of each one holds each of its fields. `SavedFinding` SHALL read `producer` from the key `persona` of an old session.

#### Scenario: The fields of the two schemas
- **WHEN** a test reads the fields of `Finding` and of `ReviewResult`
- **THEN** no field has a `SkipJsonSchema` annotation

#### Scenario: A finding of an old session
- **WHEN** a saved finding holds the key `persona` with the value `devsecops` and no key `producer`
- **THEN** the loaded finding has the producer `devsecops`
