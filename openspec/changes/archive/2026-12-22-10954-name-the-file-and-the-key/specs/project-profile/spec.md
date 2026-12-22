# Spec Delta

## ADDED Requirements

### Requirement: An ansible.cfg that the parser refuses names the file
When the repository has an `ansible.cfg` that `configparser` cannot parse, `resolve_profile` SHALL raise `ConfigurationError` with the key `ansible.cfg`. The message SHALL name `ansible.cfg` and the message of the parser error.

#### Scenario: An ansible.cfg with no section header
- **WHEN** a repository has no `.devops/project.toml`, and its `ansible.cfg` holds the line `inventory = hosts` with no section header
- **THEN** a test of `resolve_profile` catches `ConfigurationError` with error code `CONFIGURATION_ERROR`, key `ansible.cfg`, and a message that names `ansible.cfg` and holds `File contains no section headers`

#### Scenario: A project file beside an ansible.cfg that the parser refuses
- **WHEN** `.devops/project.toml` holds a valid profile and `ansible.cfg` has no section header
- **THEN** `resolve_profile` raises the same `ConfigurationError` with the key `ansible.cfg`

### Requirement: A model error of the profile names each failed key
When the merged profile does not fit the profile model, `resolve_profile` SHALL raise `ConfigurationError` with the key `.devops/project.toml` whose message names each failed key, as the dotted location that Pydantic gives, and the Pydantic reason of that key.

#### Scenario: A value of the wrong type
- **WHEN** `.devops/project.toml` sets `[docs]` and `unpublished = "AGENTS.md"`, and every other value fits the profile model
- **THEN** a test of `resolve_profile` catches `ConfigurationError` whose message names `.devops/project.toml`, the key `docs.unpublished` and the reason `Input should be a valid list`

#### Scenario: Two failed keys
- **WHEN** `.devops/project.toml` sets `[ansible]` with `hosts = 3` and `[docs]` with `unpublished = "AGENTS.md"`
- **THEN** `ConfigurationError` names `.devops/project.toml`, the key `ansible.hosts` with the reason `Extra inputs are not permitted`, and the key `docs.unpublished` with the reason `Input should be a valid list`
