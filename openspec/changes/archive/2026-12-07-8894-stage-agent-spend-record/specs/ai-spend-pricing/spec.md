# Delta Specification: ai-spend-pricing

## MODIFIED Requirements

### Requirement: Agent run is priced at the deployment that answered
Both `spend_capability` and `record_run_spend` SHALL price a gateway agent call at the deployment model captured from `x-litellm-model-name`.

#### Scenario: An agent run answered by the order-2 deployment
- **WHEN** a test runs an agent or `record_run_spend` on a gateway stub answering with `x-litellm-model-name` set to `openrouter/deepseek/deepseek-v4.1-flash` and 1,000,000 input tokens
- **THEN** the ledger row records `openrouter/deepseek/deepseek-v4.1-flash` and 0.3 USD rather than 0.0784 USD
