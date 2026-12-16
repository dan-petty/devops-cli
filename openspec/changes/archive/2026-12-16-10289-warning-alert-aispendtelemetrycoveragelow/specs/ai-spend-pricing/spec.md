# Delta Specification: ai-spend-pricing

## MODIFIED Requirements

### Requirement: Each AI request records its bounded call path
`devops_cli_ai_requests_total` and each new spend ledger row SHALL carry a `call_path` value from the closed tuple `AI_CALL_PATHS` (`llm_client_chat`, `llm_client_stream`, `pydantic_ai`, `embeddings`, `kilo_cli`) defined in `src/devops_cli/telemetry/instruments.py`. The recorder MUST raise `ValueError` for any unlisted `call_path` before writing a ledger row or emitting a counter sample. Existing ledger rows without `call_path` SHALL migrate in place with an empty string.

#### Scenario: Each client path sets its own call path
- **WHEN** requests are recorded on the chat, stream, and pydantic-ai paths
- **THEN** the `devops_cli_ai_requests_total` samples and spend ledger rows carry `llm_client_chat`, `llm_client_stream`, and `pydantic_ai`

#### Scenario: The Kilo stage engine records its own call path
- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k records_gateway_spend` runs a Kilo stage attempt
- **THEN** the spend ledger row of each `step_finish` event carries `call_path="kilo_cli"`, and `-k emits_spend_counter` shows the same value on the `devops_cli_ai_requests_total` point

#### Scenario: An unknown call path is rejected
- **WHEN** a caller records a request with `call_path="unknown_path"`
- **THEN** the recorder raises `ValueError`, emits no counter sample, and writes no ledger row

#### Scenario: Telemetry reference names call_path
- **WHEN** `devops docs generate` builds `docs/TELEMETRY.md` from `INSTRUMENTS`
- **THEN** the description of `devops_cli_ai_requests_total` names `call_path`

### Requirement: A hosted gateway call is priced at the deployment model that the gateway names
When a gateway reply names the deployment model that served the call in the `x-litellm-model-name` header, devops-cli SHALL price a hosted call at that model, which genai-prices reads as a LiteLLM model reference. When the reply names no deployment model, devops-cli SHALL price the call at the model that the client asked for. A call that a local backend served SHALL stay local. A Kilo stage call SHALL be priced at the model that the stage task asks for because no reply header reaches devops-cli.

#### Scenario: A blocking reply and a streamed reply that name `openai/gpt-4o`
- **WHEN** a `devops-chat` call through the gateway gets a reply from `https://api.openai.com` that names `openai/gpt-4o`, once as a blocking reply and once as a streamed reply
- **THEN** each row has the model `devops-chat`, the deployment model `openai/gpt-4o`, the pricing source `genai_prices:openai` and a cost of more than $0

#### Scenario: A reply that names no deployment model
- **WHEN** the reply of a hosted `devops-chat` call names no deployment model
- **THEN** the row has the model `devops-chat`, no deployment model, the pricing source `unknown` and a cost of $0

#### Scenario: An embedding request that names its deployment model
- **WHEN** a gateway embedding reply from `https://api.openai.com` names `openai/text-embedding-3-small` and counts 1,000,000 input tokens for the model `bge-m3:latest`
- **THEN** the row has the model `bge-m3:latest`, the deployment model `openai/text-embedding-3-small`, the pricing source `genai_prices:openai` and a cost of $0.02

#### Scenario: Deployment models of other providers
- **WHEN** hosted replies name `openai/gpt-4o`, `openai/text-embedding-3-small`, `bedrock/anthropic.claude-3-5-sonnet-20240620-v1:0`, `openrouter/anthropic/claude-3.5-sonnet` and two times `openai/gpt-9-preview`, and a local backend names `ollama_chat/qwen3.8:27b`
- **THEN** the pricing sources are `genai_prices:openai`, `genai_prices:openai`, `genai_prices:aws`, `genai_prices:openrouter`, two times `unknown`, and `local`, and one warning names `openai/gpt-9-preview` and the provider `litellm`

#### Scenario: A Kilo stage call is priced at the route of the stage task
- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k records_gateway_spend` reads the spend ledger rows of a Kilo stage attempt
- **THEN** each row has the stage task model as its `model`, and the adapter gives no deployment model of its own
