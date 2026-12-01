## MODIFIED Requirements

### Requirement: The sandbox ConfigMap keeps a number under a credential-like name
The rendered `devops-cli-config-sandbox` MUST keep a key whose name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` when its value is a number or a boolean, because a number or a boolean is no credential: each credential of the settings is text.

#### Scenario: Token budgets of a template
- **WHEN** the sandbox ConfigMap is rendered from a template that holds `roadmap.stage.step_tokens` and `roadmap.review.token_budget` as numbers
- **THEN** the rendered devops-cli.yaml value holds the two keys with their template values
