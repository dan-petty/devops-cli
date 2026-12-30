# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Portkey gateway provider and settings key are removed`
- TO: `### Requirement: The settings load refuses the key ai.portkey_url`

## MODIFIED Requirements

### Requirement: The settings load refuses the key ai.portkey_url
`CONST_REMOVED_CONFIG_KEYS` SHALL include `ai.portkey_url`, so that the load of a config file that holds this key fails and names the command that removes it.

#### Scenario: Cascade builds with ai.portkey_url unset and removed key is refused
- **WHEN** `cascade` builds from settings without `ai.portkey_url`, and when a config file declaring `ai.portkey_url` is loaded
- **THEN** `cascade` resolves without `ConfigurationError` and includes only LiteLLM and Ollama, while loading `ai.portkey_url` fails naming `devops config unset ai.portkey_url`
