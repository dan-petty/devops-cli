# ai-spend-pricing Specification

## MODIFIED Requirements

### Requirement: The savings queries price the gateway's local tokens
Each savings query of the AI spend dashboard SHALL multiply the local tokens by the constant `reference_price_usd_per_token` on operation and token type. The local tokens SHALL be the gateway's `litellm_input_tokens_metric_total` (prompt) and `litellm_output_tokens_metric_total` (completion) with `api_provider` `ollama_chat` (chat), `ollama` (embeddings), or `hosted_vllm` (embeddings). A savings query SHALL NOT read `devops_cli_ai_tokens_total`.

#### Scenario: The savings queries
- **WHEN** the savings queries of the dashboard are read
- **THEN** there are 6, each selects both gateway token counters with `api_provider=~"ollama_chat|ollama|hosted_vllm"`, maps `ollama_chat` to chat and `ollama|hosted_vllm` to embeddings, multiplies by the constant on operation and token type, and reads no `devops_cli_ai_tokens_total`

#### Scenario: A range with hosted tokens that a client marked local
- **WHEN** the recorded answer of Prometheus to the query of "Local Cloud Savings in Range" for the 6 h to 2026-11-16T01:35Z is read, a range that starts before #5874 went live
- **THEN** the query is the query of the panel, and the answer is the total of the recorded series of `ollama_chat` and `ollama` at the dashboard prices, $0.149, and the openrouter tokens add nothing

#### Scenario: Savings in range over fixture series
- **WHEN** promtool evaluates Local Cloud Savings in Range over 24 h of gateway token series worth $2 an hour at the reference prices, with a gateway restart, hosted DeepSeek tokens and a client series that gives hosted tokens `local="true"`, or with `hosted_vllm` embedding tokens
- **THEN** the panel prices `ollama_chat`, `ollama`, and `hosted_vllm` tokens at the reference prices and ignores hosted tokens

### Requirement: Local savings by backend show each in-cluster service
Local savings by backend server: USD per hour SHALL show one series for each Kubernetes service of an in-cluster Ollama or TEI backend, with the legend `{{backend}}`. The query SHALL join the tokens on `model_id` to the service name in the `api_base` of `litellm_deployment_total_requests_total`, and a deployment with no `api_base` SHALL take the name of its `litellm_model_name`. No series SHALL name only the gateway.

#### Scenario: Two groups on one service and an embedding deployment
- **WHEN** promtool evaluates the panel over fixture series in which `ollama-48gib-fast` runs $1 an hour, two groups on `ollama-64gib-standard` run $0.50 and $0.25 an hour, an embedding deployment with no `api_base` runs $0.25 an hour, and the deployment counter also has series with no `api_base` and with no `model_id`
- **THEN** the panel gives `ollama-48gib-fast` $1, `ollama-64gib-standard` $0.75 and `qwen3-embedding:0.6b` $0.25 for the hour

#### Scenario: TEI embedding deployment with `hosted_vllm`
- **WHEN** promtool evaluates Local savings by backend server: USD per hour over fixture series for a `hosted_vllm` deployment whose `api_base` is `http://tei-qwen3-embedding-8b.llm.svc.cluster.local:8080/v1`
- **THEN** the panel reports the embedding savings under `backend="tei-qwen3-embedding-8b"`
