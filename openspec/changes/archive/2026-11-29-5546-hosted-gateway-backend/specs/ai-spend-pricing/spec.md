## ADDED Requirements

### Requirement: A hosted call names its provider on the metric
`track_request_spend` SHALL set the `backend` label of `devops_cli_ai_requests_total` to the LiteLLM provider of `served_model` when `served_by` names no backend.

#### Scenario: OpenRouter deployment with no API base
- **WHEN** A test calls `track_request_spend` with `served_by=None` and `served_model="openrouter/deepseek/deepseek-v4.1-flash-1017:floor"`
- **THEN** the `backend` label of `devops_cli_ai_requests_total` is `openrouter`

### Requirement: The ledger row and the metric share one backend
`track_request_spend` and `SpendLedger.record_request` MUST take the backend of the ledger row and of the metric label from `backend_label`, so the two values are equal.

#### Scenario: Ledger row of a hosted call
- **WHEN** A test calls `track_request_spend` with `served_by=None` and `served_model="openrouter/deepseek/deepseek-v4.1-flash-1017:floor"`
- **THEN** the ledger row `backend` is `openrouter` and equals the metric `backend` label

### Requirement: Each hosted provider prefix names that provider
`backend_label` SHALL return the first segment of `served_model` before `/` when `served_by` names no backend.

#### Scenario: Anthropic deployment with no API base
- **WHEN** A test calls `track_request_spend` with `served_by=None` and `served_model="anthropic/claude-sonnet-5-5"`
- **THEN** the `backend` label is `anthropic`

### Requirement: An Ollama call keeps its host label
`backend_label` SHALL return the host label of `served_by` before reading the provider prefix of `served_model`.

#### Scenario: Ollama deployment that sets an API base
- **WHEN** A test calls `track_request_spend` with `served_by="http://ollama-48gib-fast.llm.svc.cluster.local:11434"` and `served_model="ollama_chat/qwen3.8:27b"`
- **THEN** the `backend` label is `ollama-48gib-fast`

### Requirement: No header names no backend
`backend_label` MUST return an empty string when `served_by` is empty and `served_model` has no provider prefix.

#### Scenario: A reply with no host and no provider prefix
- **WHEN** A test calls `track_request_spend` with `served_by=None` and `served_model="qwen3.8:27b"`
- **THEN** the `backend` label is the empty string
