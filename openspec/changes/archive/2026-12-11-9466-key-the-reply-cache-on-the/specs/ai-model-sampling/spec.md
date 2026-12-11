## ADDED Requirements

### Requirement: Reply cache key holds the sent reasoning effort
The `reasoning_effort` in the options that the response cache key hashes SHALL be the configured effort for a model with `supports_reasoning`, and the effort that the request sends for a chat model of the gateway, also when `supports_reasoning` is false.

#### Scenario: Cache keys partition reasoning efforts of a gateway chat model
- **WHEN** two `chat_structured` calls of the task `refine` on provider `gateway`, with the cache on and the same system and user text, have different values of `ai.tasks.refine.reasoning_effort`, such as no effort and `low`
- **THEN** both calls reach the gateway stub, and two such calls with the same effort send one request
