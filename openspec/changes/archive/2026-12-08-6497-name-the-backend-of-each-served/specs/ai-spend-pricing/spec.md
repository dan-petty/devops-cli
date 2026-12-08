## ADDED Requirements

### Requirement: Agent gateway client captures the backend api base
The gateway HTTP client of an agent run MUST capture the `x-litellm-model-api-base` response header of each call and expose it on `GatewayCallModel.served_backend` for agent spend hooks, beside the deployment model of `x-litellm-model-name`, for a blocking call and for a streamed one.

#### Scenario: A local agent reply names the backend api base
- **WHEN** an agent runs against a gateway stub whose reply sets `x-litellm-model-api-base` to `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` and sets no `x-litellm-model-name`
- **THEN** the gateway model keeps `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` in `served_backend` and keeps no `served_model`

#### Scenario: A streamed local reply names the backend api base
- **WHEN** the same stub answers a streamed agent run
- **THEN** the gateway model keeps `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` in `served_backend`

### Requirement: An agent gateway call names the backend that served it
`spend_capability` and `record_run_spend` MUST pass the backend api base of the gateway model to `track_request_spend` as `served_by`, so the `backend` field of the spend ledger row and the `backend` label of `devops_cli_ai_requests_total` name the host of the backend. The `provider` label MUST stay `gateway`.

#### Scenario: An agent call served by a local backend
- **WHEN** an agent runs a blocking call and a streamed call against a gateway stub whose reply sets `x-litellm-model-api-base` to `http://ollama-48gib-fast.ollama.svc.cluster.local:11434` and `x-litellm-model-name` to `ollama_chat/qwen3.8:27b`
- **THEN** the `backend` field of the ledger row and the `backend` label of the metric sample are both `ollama-48gib-fast`, and the `provider` label of the sample is `gateway`

#### Scenario: A run served by a local backend
- **WHEN** `record_run_spend` records a run whose model keeps the backend api base `http://ollama-48gib-fast.ollama.svc.cluster.local:11434`
- **THEN** the `backend` field of the ledger row is `ollama-48gib-fast` and its `served_by` is `http://ollama-48gib-fast.ollama.svc.cluster.local:11434`

#### Scenario: A hosted agent call keeps its provider label
- **WHEN** an agent runs against a gateway stub whose reply sets `x-litellm-model-name` to `openrouter/anthropic/claude-sonnet-5-5` and sets no `x-litellm-model-api-base`
- **THEN** the `backend` field of the ledger row and the `backend` label of the metric sample are both `openrouter`
