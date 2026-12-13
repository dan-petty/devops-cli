# Spec Delta

## ADDED Requirements

### Requirement: The override config layer cannot set a row mode
The settings load SHALL refuse a dotted key of a setting whose type is `RowMode` in the file that `DEVOPS_CLI_CONFIG_OVERRIDE` names. It SHALL raise `ConfigurationError` with `key` set to that dotted key and a message that names the file and the ADR 0048 rule. The project file, the global file and the product base ConfigMap SHALL keep their row modes.

#### Scenario: An override file sets a row mode
- **WHEN** `DEVOPS_CLI_CONFIG_OVERRIDE` names a file that sets `roadmap.brain.mode` to `on`, and the settings load
- **THEN** `load_settings()` raises `ConfigurationError` with `key` equal to `roadmap.brain.mode`, and the message names the override file and states that the merge of a person in the product base sets a row mode

#### Scenario: Each RowMode field is refused
- **WHEN** the override file sets the dotted key of any field of the settings whose type is `RowMode`
- **THEN** `load_settings()` raises `ConfigurationError` with `key` equal to that dotted key

#### Scenario: A project file keeps a row mode
- **WHEN** `DEVOPS_CLI_CONFIG` names a file that sets `roadmap.brain.mode` to `on`, no override file is set, and the settings load
- **THEN** `load_settings()` returns and `settings.roadmap.brain.mode` is `on`

#### Scenario: The override file keeps a key that is not a row mode
- **WHEN** the override file sets `roadmap.implement.repair_rounds` and `service.github_app.installation_ids`, and the settings load
- **THEN** `load_settings()` returns and both values are set
