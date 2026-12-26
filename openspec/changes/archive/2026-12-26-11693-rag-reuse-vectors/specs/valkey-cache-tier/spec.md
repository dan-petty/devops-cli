## MODIFIED Requirements

### Requirement: The Valkey embedding key holds the request identity
The Valkey embedding cache SHALL key each vector by the service that answers, the model name and the text that the embedding request sends, so a direct OpenAI request and a gateway request for one configured model use different keys. The service SHALL be the gateway when `ai.gateway_enabled` sends the request there, and the provider otherwise. The key of a direct Ollama request SHALL also hold the context length of the request.

#### Scenario: A direct OpenAI write and a gateway read
- **WHEN** a direct OpenAI engine writes the vector of a text and a gateway engine with the same configured model reads that text
- **THEN** the gateway engine gets no vector from Valkey and sends the text to the gateway

#### Scenario: A document and a query keep two keys
- **WHEN** one text is embedded as a document and as a query
- **THEN** Valkey holds two keys for the text

#### Scenario: Another input of the vector
- **WHEN** two engines differ only in the model name, the provider, `ai.gateway_enabled` or the context length of a direct Ollama request
- **THEN** they give two keys for one text
