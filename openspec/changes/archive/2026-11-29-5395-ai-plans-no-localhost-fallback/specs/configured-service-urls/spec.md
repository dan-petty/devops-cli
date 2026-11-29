## ADDED Requirements

### Requirement: AI dry-run plans take every service endpoint from configuration
Every AI, RAG, and gateway dry-run request plan SHALL resolve LLM, gateway, and Qdrant targets from active configuration using `resolve_ai_plan_base`, `settings.ai.get_ollama_urls`, `settings.ai.gateway_url`, and `settings.qdrant.url`. When a required URL setting is unset, the plan target SHALL name that setting as a placeholder (`<ai.ollama_urls>`, `<ai.gateway_url>`, `<qdrant.url>`) and SHALL NOT fall back to a hardcoded localhost, loopback, OpenAI, or default cluster URL. `net-localhost-fallback` SHALL also reject list-literal fallbacks such as `or ["http://localhost:11434"]`.

#### Scenario: AI chat and agent plans without Ollama URLs
- **WHEN** `ai.provider` is `ollama` and `ai.ollama_urls` is empty
- **THEN** `plan_ai_chat`, `plan_ai_agents`, and `plan_ai_test` plan `POST <ai.ollama_urls>/api/chat` and `plan_ai_models` plans `GET <ai.ollama_urls>/api/tags`

#### Scenario: Gateway and Qdrant dry-run plans without configured URLs
- **WHEN** `ai.gateway_url` and `qdrant.url` are unset
- **THEN** gateway plans use `<ai.gateway_url>` and Qdrant plans use `<qdrant.url>`
