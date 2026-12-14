## ADDED Requirements

### Requirement: Each AI request records its bounded call path
`devops_cli_ai_requests_total` and each new spend ledger row SHALL carry a `call_path` value from the closed tuple `AI_CALL_PATHS` (`llm_client_chat`, `llm_client_stream`, `pydantic_ai`, `embeddings`) defined in `src/devops_cli/telemetry/instruments.py`. The recorder MUST raise `ValueError` for any unlisted `call_path` before writing a ledger row or emitting a counter sample. Existing ledger rows without `call_path` SHALL migrate in place with an empty string.

#### Scenario: Each client path sets its own call path
- **WHEN** requests are recorded on the chat, stream, and pydantic-ai paths
- **THEN** the `devops_cli_ai_requests_total` samples and spend ledger rows carry `llm_client_chat`, `llm_client_stream`, and `pydantic_ai`

#### Scenario: An unknown call path is rejected
- **WHEN** a caller records a request with `call_path="unknown_path"`
- **THEN** the recorder raises `ValueError`, emits no counter sample, and writes no ledger row

#### Scenario: Telemetry reference names call_path
- **WHEN** `devops docs generate` builds `docs/TELEMETRY.md` from `INSTRUMENTS`
- **THEN** the description of `devops_cli_ai_requests_total` names `call_path`
