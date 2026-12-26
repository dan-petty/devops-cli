# Spec delta: rag-ingest

## MODIFIED Requirements

### Requirement: One embedding request at a time
The settings that the ingest pod loads from its variables and its mounted configuration MUST hold `ai.gateway_concurrency.embedding` at 1.

#### Scenario: Embedding concurrency of the template
- **WHEN** `uv run pytest -n 0 tests/k8s/test_manifest_variables.py -k one_embedding_request` loads the settings from the plain variables of WorkflowTemplate `rag-ingest` and the ConfigMaps that it mounts
- **THEN** `ai.gateway_concurrency` is `{"embedding": 1}`
