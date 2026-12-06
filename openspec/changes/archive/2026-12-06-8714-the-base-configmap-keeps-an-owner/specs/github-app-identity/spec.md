## ADDED Requirements

### Requirement: An empty installation_ids map names the setting and the overrides file

A process that needs an installation and holds `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` SHALL refuse an empty `service.github_app.installation_ids` with a message that names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and ConfigMap `devops-cli-config-overrides`. `devops serve --service` SHALL exit with status 1 with that message. Neither SHALL send a GitHub request. The refusal SHALL run where the code needs an installation, not when the settings load.

#### Scenario: A token lookup with an empty map
- **WHEN** `service.github_app` sets App 1001 and slug `devops-roadmap`, `installation_ids` is empty, the environment holds the key, and the process asks for its token
- **THEN** it raises `ConfigurationError` whose message names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and `devops-cli-config-overrides`, and the process sends no GitHub request

#### Scenario: The Service starts with an empty map
- **WHEN** `devops serve --service` reads settings that set `service.repos`, App 1001, slug `devops-roadmap` and an empty `installation_ids`, and the environment holds the key
- **THEN** it exits with status 1, and its output names `service.github_app.installation_ids`, `DEVOPS_CLI_CONFIG_OVERRIDE` and `devops-cli-config-overrides`
