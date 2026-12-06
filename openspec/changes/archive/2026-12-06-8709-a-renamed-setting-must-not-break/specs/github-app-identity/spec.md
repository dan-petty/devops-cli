## ADDED Requirements

### Requirement: The service.github_app section refuses a key that it does not declare
A settings load SHALL accept only the keys that `service.github_app` declares. Any other key of that section SHALL stop the load with the configuration error of a refused config-file key, also when the section sets a declared key beside it.

#### Scenario: The old installation key alone
- **WHEN** a config file sets `service.github_app.installation_id` and sets no `service.github_app.installation_ids`
- **THEN** the load fails with the error code `CONFIGURATION_ERROR`, and the message names that config file, `service.github_app.installation_id` and `service.github_app.installation_ids`

#### Scenario: The old installation key beside the new key
- **WHEN** a config file sets `service.github_app.installation_id` and `service.github_app.installation_ids`
- **THEN** the load fails with the error code `CONFIGURATION_ERROR`, and the message names that config file and `service.github_app.installation_ids`

#### Scenario: Only the new installation key
- **WHEN** a config file sets `service.github_app.installation_ids` with the owner `example-org` and the installation ID 42, and sets no old key
- **THEN** the settings load, and `service.github_app.installation_ids` is `{"example-org": 42}`
