# github-project-sync Delta Specification

## ADDED Requirements

### Requirement: Project template and views commands are removed
The repository MUST NOT track `.github/project-template.json`, MUST NOT register `devops gh views`, `devops gh project status`, `devops gh project audit`, or `devops gh project template`, MUST NOT expose the five removed MCP tools or two MCP resources, and `devops gh project workflows list` MUST require `--project-number`.

#### Scenario: Missing project number stops workflows list
- **WHEN** `uv run devops gh project workflows list` runs without `--project-number`
- **THEN** the command exits 1 and its message names `--project-number`
