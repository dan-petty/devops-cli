## ADDED Requirements

### Requirement: Reply cache key holds the sent reasoning effort
The `reasoning_effort` in the options that the response cache key hashes SHALL be the configured effort for a model with `supports_reasoning`. For a chat model of the gateway with `supports_reasoning` false, it SHALL be the effort that the bridge sends for a `chat_structured` call, and `None` for a `client.chat` call, because the driver of `client.chat` sends no effort.

#### Scenario: Cache keys partition reasoning efforts of a gateway chat model
- **WHEN** two `chat_structured` calls of the task `refine` on provider `gateway`, with the cache on and the same system and user text, have different values of `ai.tasks.refine.reasoning_effort`, such as no effort and `low`
- **THEN** both calls reach the gateway stub, and two such calls with the same effort send one request

#### Scenario: A chat call of a gateway chat model takes no effort in its key
- **WHEN** two `client.chat` calls of the task `refine` on provider `gateway`, with the cache on and the same system and user text, have no effort and `low` in `ai.tasks.refine.reasoning_effort`
- **THEN** only the first call reaches the gateway stub, and its request body holds no `reasoning_effort` key
