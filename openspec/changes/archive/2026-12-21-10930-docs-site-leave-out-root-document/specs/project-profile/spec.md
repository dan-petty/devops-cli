# Spec Delta

## ADDED Requirements

### Requirement: The profile names the root documents that the docs site does not publish

The project profile SHALL hold the list `docs.unpublished` of file names, empty when no layer gives it. `resolve_profile` SHALL refuse a value that is not a list of text with `ConfigurationError`. The docs site build, not the profile, checks that each name is a root document of the site.

#### Scenario: The project file names two documents

- **WHEN** `.devops/project.toml` sets `[docs] unpublished = ["AGENTS.md", "CHANGELOG.md"]`
- **THEN** the profile holds the two names with the source `.devops/project.toml`, and they are values to declare

#### Scenario: A value that is not a list

- **WHEN** `.devops/project.toml` sets `[docs] unpublished = "AGENTS.md"`
- **THEN** `ConfigurationError` names `.devops/project.toml`
