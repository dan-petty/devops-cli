# Spec delta: config-commands

## ADDED Requirements

### Requirement: Each variable of a manifest sets a setting or a credential
Each `DEVOPS_CLI_*` variable that a manifest in `k8s/` sets SHALL be one that devops-cli declares for a setting, a credential or a configuration file. A test SHALL fail with the name and the file of any other variable.

#### Scenario: A variable that nothing reads
- **WHEN** a container of a manifest sets `DEVOPS_CLI_AI_GATEWAY_CONCURRENCY_EMBEDDING`, and `uv run pytest -n 0 tests/k8s/test_manifest_variables.py` runs
- **THEN** the run fails, and its output names the variable and the file of the manifest

### Requirement: A variable gives the gateway concurrency as a JSON object
`DEVOPS_CLI_AI_GATEWAY_CONCURRENCY` SHALL set `ai.gateway_concurrency` from a JSON object of request kind to number of requests. Other text SHALL stop the load with a message that names the setting.

#### Scenario: A JSON object
- **WHEN** the variable is `{"embedding": 1}`
- **THEN** `ai.gateway_concurrency` is `{"embedding": 1}`

#### Scenario: Other text
- **WHEN** the variable is `embedding=1`
- **THEN** the load of the settings fails, and the message names `ai.gateway_concurrency`
