## MODIFIED Requirements

### Requirement: Activity request
The activity reader MUST request the OpenRouter activity endpoint for the day with the management key as a bearer token. The inference key of the gateway cannot read the activity endpoint (#8342).

#### Scenario: The request names the day and the key
- **WHEN** A unit test runs the reader for `2026-11-17` with `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` set to a test key and a fake HTTP transport.
- **THEN** The recorded request is `GET https://openrouter.ai/api/v1/activity?date=2026-11-17` with the header `Authorization: Bearer <test key>`.

## ADDED Requirements

### Requirement: The inference key is no reconciliation key
The command MUST NOT use `DEVOPS_CLI_OPENROUTER_API_KEY` for the activity request.

#### Scenario: Only the inference key is set
- **WHEN** A unit test runs the command with `DEVOPS_CLI_OPENROUTER_API_KEY` set and `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` empty.
- **THEN** The command exits 1 and its message names the management key.

### Requirement: Management key Secret
Secret `devops/openrouter-activity` MUST hold `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` from the keyring value `openrouter_management_key`. The row MUST NOT adopt the key of Secret `llm/llm-gateway-secrets`, because that key is an inference key (#8342).

#### Scenario: The cluster Secret plan reads the management key
- **WHEN** A unit test builds the cluster Secret plan.
- **THEN** The `devops/openrouter-activity` Secret holds `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` with no `adopt_from` reference.

## REMOVED Requirements

### Requirement: Reconciliation key
**Reason**: The Secret row adopted the inference key of the gateway, which the activity endpoint refuses with HTTP 403. The requirement "Management key Secret" replaces it (#8342).
**Migration**: A person types the management key with `devops config set openrouter.management_key`, and an agent runs `devops k8s push-secrets --only devops/openrouter-activity`.
