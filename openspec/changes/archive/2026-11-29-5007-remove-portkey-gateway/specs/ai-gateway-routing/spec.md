# ai-gateway-routing Specification

## MODIFIED Requirements

### Requirement: The AI API key goes only to the configured gateway
The model query of a gateway SHALL send the AI API key only to a configured gateway. A configured gateway has the scheme, host and port of `ai.gateway_url`. `devops ai gateway routes` and `devops ai gateway tune` SHALL get this rule. A URL of another origin SHALL get no key, and so SHALL any URL when no gateway is configured. When such a gateway answers HTTP 401 or 403 and a key is set, the error SHALL say that the gateway got no key. It SHALL NOT ask for a key.

#### Scenario: The configured origin
- **WHEN** `--gateway-url` has the origin of `ai.gateway_url`, with the same path, another path or another spelling of the host
- **THEN** the request carries the AI API key

#### Scenario: Another origin
- **WHEN** `--gateway-url` has another host, another port, a port that starts with the configured port, or another scheme, or no gateway is configured
- **THEN** the request carries no AI API key

#### Scenario: Another gateway refuses the request
- **WHEN** a gateway of another origin answers HTTP 401 and the AI API key is set
- **THEN** the error says that this gateway got no key, because the key goes only to the configured gateway
- **AND** the error holds the host and port of that gateway and no URL

## ADDED Requirements

### Requirement: Portkey gateway provider and settings key are removed
`AIConfig` SHALL NOT declare `portkey_url`, `CONST_REMOVED_CONFIG_KEYS` SHALL include `ai.portkey_url`, `CONST_AI_GATEWAY_PROVIDERS`, `CONST_AI_CASCADE_PROVIDERS`, and `CONST_AI_GATEWAY_URL_SETTINGS` SHALL hold no `portkey` entry, and `MANIFESTS_BY_STACK` SHALL hold no `llm/portkey/` path.

#### Scenario: Cascade builds with ai.portkey_url unset and removed key is refused
- **WHEN** `cascade` builds from settings without `ai.portkey_url`, and when a config file declaring `ai.portkey_url` is loaded
- **THEN** `cascade` resolves without `ConfigurationError` and includes only LiteLLM and Ollama, while loading `ai.portkey_url` fails naming `devops config unset ai.portkey_url`
