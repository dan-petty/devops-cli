## ADDED Requirements

### Requirement: The webhook URL step changes no config file
When `service.webhook_url` holds its default, the step of row 12 SHALL name the Service overrides of the environment repository and the variable `DEVOPS_CLI_SERVICE_WEBHOOK_URL`. It SHALL NOT name `devops config set`, because an agent does the step and never changes the config file.

#### Scenario: A plan with the default webhook URL
- **WHEN** a test in `tests/commands/test_repos_onboard.py` runs `devops repos onboard --all --plan` over the fake GitHub API with `service.webhook_url` at its default value
- **THEN** row 12 holds the state `person`, its step names `service.webhook_url` and the variable of the setting, it names no `devops config set`, and the fake records no request to a hooks route
