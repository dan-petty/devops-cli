## MODIFIED Requirements

### Requirement: Every model of the Service template is priced or local
Every chat and embedding model that `k8s/devops/configmap.yaml` names SHALL be a gateway group of `CONST_AI_GATEWAY_HOSTED_MODELS` or of `CONST_AI_GATEWAY_LOCAL_GROUPS`, or a model with a local prefix. A hosted group SHALL have a price, and a local group SHALL be local.

#### Scenario: The models of the Service template
- **WHEN** `uv run pre-commit run kubeconform --all-files --hook-stage manual` runs
- **THEN** no hosted group has the pricing source `unknown`, and each local group is local

### Requirement: The AI spend dashboard holds the reference prices of the Service
The hidden constant `reference_price_usd_per_token` of `ai-spend.json` SHALL hold, for each operation and token type, the price that the pricing registry of the spend reports gives the reference model of the operation under the settings of `k8s/devops/configmap.yaml`: `ai.reference_model` for chat and `ai.reference_embedding_model` for embeddings. Its description SHALL name both models and `price_overrides`. No recording rule SHALL hold a reference price.

#### Scenario: The dashboard holds the prices of the Service ConfigMap template
- **WHEN** a test builds the pricing registry from the settings of the ConfigMap template and reads the dashboard and the Prometheus values
- **THEN** the constant holds the price of each reference model for prompt and completion tokens, its description names `qwen3.8:27b`, `qwen/qwen3-embedding-8b` and `price_overrides`, and no recording rule records a price

#### Scenario: The template holds the owner's reference prices
- **WHEN** `uv run pre-commit run kubeconform --all-files --hook-stage manual` runs
- **THEN** the reference models are `qwen3.8:27b` and `qwen/qwen3-embedding-8b`, and the registry prices them at 0.035 USD prompt and 1.50 USD completion, and 0.01 USD prompt and 0 USD completion, per million tokens

### Requirement: The savings queries price the gateway's local tokens
Each savings query of the AI spend dashboard SHALL multiply the local tokens by the constant `reference_price_usd_per_token` on operation and token type. The local tokens SHALL be the gateway's `litellm_input_tokens_metric_total` (prompt) and `litellm_output_tokens_metric_total` (completion) with `api_provider` `ollama_chat` (chat), `ollama` (embeddings), or `hosted_vllm` (embeddings). A savings query SHALL NOT read `devops_cli_ai_tokens_total`.

#### Scenario: The savings queries
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** there are 6, each selects both gateway token counters with `api_provider=~"ollama_chat|ollama|hosted_vllm"`, maps `ollama_chat` to chat and `ollama|hosted_vllm` to embeddings, multiplies by the constant on operation and token type, and reads no `devops_cli_ai_tokens_total`

#### Scenario: A range with hosted tokens that a client marked local
- **WHEN** `uv run devops prometheus query` evaluates "Local Cloud Savings in Range" over the recorded 6 h range to 2026-11-16T01:35Z
- **THEN** the query is the query of the panel, and the answer is the total of the recorded series of `ollama_chat` and `ollama` at the dashboard prices, $0.149, and the openrouter tokens add nothing

#### Scenario: Savings in range over fixture series
- **WHEN** promtool evaluates Local Cloud Savings in Range over 24 h of gateway token series worth $2 an hour at the reference prices, with a gateway restart, hosted DeepSeek tokens and a client series that gives hosted tokens `local="true"`, or with `hosted_vllm` embedding tokens
- **THEN** the panel prices `ollama_chat`, `ollama`, and `hosted_vllm` tokens at the reference prices and ignores hosted tokens
