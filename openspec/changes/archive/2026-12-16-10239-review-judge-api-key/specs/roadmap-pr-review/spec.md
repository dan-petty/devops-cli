# Spec Delta

## ADDED Requirements

### Requirement: The judge sends the AI API key to the gateway
The model judge of the step SHALL send the AI API key of the configuration (`ai.api_key`, `DEVOPS_CLI_AI_API_KEY`) with its request to the configured gateway. A review whose model call ends with HTTP 401 because the judge sent no key SHALL NOT happen when the key is set.

#### Scenario: The judge builds its client with the key
- **WHEN** a test sets `DEVOPS_CLI_AI_API_KEY`, builds the judge with no client, and asks it for a verdict
- **THEN** the client factory gets that key as `api_key`

#### Scenario: A pod that holds the key gets a model verdict
- **WHEN** an agent reads the next `review-*` pod after the release, `kubectl -n devops logs <pod> -c agent`
- **THEN** the log ends `"result": "ok"`, and the `publish` log has `source=model`
