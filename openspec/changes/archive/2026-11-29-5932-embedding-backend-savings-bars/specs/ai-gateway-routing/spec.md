## ADDED Requirements

### Requirement: Embedding deployment id
The gateway render SHALL set `model_info.id` to the service name on each Ollama embedding deployment.

#### Scenario: Render names each embedding deployment
- **WHEN** `uv run pytest tests/ai/test_ai_gateway_render.py -k embedding_model_info_id` runs
- **THEN** The test passes and each rendered embedding deployment has a `model_info.id` equal to the service name of its `api_base` host.
