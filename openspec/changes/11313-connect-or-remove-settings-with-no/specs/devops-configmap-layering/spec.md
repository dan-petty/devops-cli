# Spec Delta

## MODIFIED Requirements

### Requirement: Layered DEVOPS_CLI_CONFIG_OVERRIDE settings source
The settings loader SHALL read an optional YAML file named by `DEVOPS_CLI_CONFIG_OVERRIDE` with higher precedence than `DEVOPS_CLI_CONFIG`, project config, and global config, and lower precedence than `DEVOPS_CLI_*` environment variables, including cache invalidation and `devops config audit-keys`.

#### Scenario: Override file supersedes project config below env vars
- **WHEN** `DEVOPS_CLI_CONFIG_OVERRIDE` points to a YAML file setting `service.github_requests_per_hour` alongside a lower-layer `DEVOPS_CLI_CONFIG`
- **THEN** `load_settings()` returns the override value unless a `DEVOPS_CLI_*` environment variable overrides it
