## MODIFIED Requirements

### Requirement: The disk cache key holds the provider, the model and the text
The disk cache SHALL key each vector by the provider, the model name that the embedding request sends, and the SHA-256 of the text that the model gets. The provider SHALL be the gateway when `ai.gateway_enabled` sends the request there. A changed text, another model or another provider SHALL be a miss. Only the texts that miss SHALL go to the model, and a hit SHALL give the floats that the model sent.

#### Scenario: Two of five texts changed
- **WHEN** a run embeds five texts and a second run embeds the same five texts with two of them changed
- **THEN** the second run sends only the two changed texts to the model

#### Scenario: Another model
- **WHEN** a run embeds a text, and a second run embeds the same text with another embedding model
- **THEN** the second run sends the text to the model

#### Scenario: A direct OpenAI request and the gateway
- **WHEN** a run with the provider `openai` and no gateway embeds a text for the model `qwen3-embedding:0.6b`, so that the request names `qwen3-embedding:0.6b`, and a second run embeds the same text for the same model through the gateway
- **THEN** the second run sends the text to the model

#### Scenario: A second run gets the same vectors
- **WHEN** a run embeds two texts and a second run embeds the same two texts
- **THEN** the second run sends no request and gets the vectors of the first run

#### Scenario: The gateway switch
- **WHEN** a run with the provider `openai` embeds a text, and a second run with the same provider and `ai.gateway_enabled` embeds it again
- **THEN** the second run sends the text to the model
