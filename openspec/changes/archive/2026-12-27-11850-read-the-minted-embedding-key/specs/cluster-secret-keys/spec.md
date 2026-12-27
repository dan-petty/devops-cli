## ADDED Requirements

### Requirement: Product table omits the minted key of the brain endpoint
`CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py` SHALL hold no row for Secret `devops/brain-mcp-llm-key` and no keyring source for the embedding key of `brain-mcp`.

#### Scenario: No row writes the minted Secret
- **WHEN** a test reads `CLUSTER_SECRETS`
- **THEN** no row has the reference `devops/brain-mcp-llm-key`, and the row `devops/brain-mcp` has no key `DEVOPS_CLI_AI_API_KEY`
