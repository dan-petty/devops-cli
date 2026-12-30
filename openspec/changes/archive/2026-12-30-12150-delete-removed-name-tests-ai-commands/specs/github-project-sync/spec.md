# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Project template and views commands are removed`
- TO: `### Requirement: The list of the project workflows needs a project number`

## MODIFIED Requirements

### Requirement: The list of the project workflows needs a project number
`devops gh project workflows list` MUST require `--project-number`.

#### Scenario: Missing project number stops workflows list
- **WHEN** `uv run devops gh project workflows list` runs without `--project-number`
- **THEN** the command exits 1 and its message names `--project-number`
