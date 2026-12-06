## MODIFIED Requirements

### Requirement: Every model of the Service template is priced or local
Every chat and embedding model that `k8s/devops/configmap.yaml` names SHALL be a gateway group of `CONST_AI_GATEWAY_HOSTED_MODELS` or of `CONST_AI_GATEWAY_LOCAL_GROUPS`, or a model with a local prefix. A hosted group SHALL have a price, and a local group SHALL be local.

#### Scenario: The models of the Service template
- **WHEN** the models of `ai.model` and of each task in the template are read
- **THEN** no hosted group has the pricing source `unknown`, and each local group is local

### Requirement: The AI spend dashboard holds the reference prices of the Service
The hidden constant `reference_price_usd_per_token` of `ai-spend.json` SHALL hold, for each operation and token type, the price that the pricing registry of the spend reports gives the reference model of the operation under the settings of `k8s/devops/configmap.yaml`: `ai.reference_model` for chat and `ai.reference_embedding_model` for embeddings. Its description SHALL name both models and `price_overrides`. No recording rule SHALL hold a reference price.

#### Scenario: The dashboard holds the prices of the Service ConfigMap template
- **WHEN** a test builds the pricing registry from the settings of the ConfigMap template and reads the dashboard and the Prometheus values
- **THEN** the constant holds the price of each reference model for prompt and completion tokens, its description names `qwen3.8:27b`, `qwen/qwen3-embedding-8b` and `price_overrides`, and no recording rule records a price

#### Scenario: The template holds the owner's reference prices
- **WHEN** the settings of the ConfigMap template are read
- **THEN** the reference models are `qwen3.8:27b` and `qwen/qwen3-embedding-8b`, and the registry prices them at 0.035 USD prompt and 1.50 USD completion, and 0.01 USD prompt and 0 USD completion, per million tokens
