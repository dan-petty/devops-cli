# Delta for ai-structured-reply-constraint

## REMOVED Requirements

### Requirement: An OpenAI model gets the response format of its pydantic-ai profile
**Reason**: Replaced by `NativeOutput` vs `PromptedOutput` selection on the resolved pydantic-ai model inside `chat_structured`.
**Migration**: Use `NativeOutput(schema)` when the resolved model profile supports JSON-schema output and the provider is not `copilot`.

### Requirement: A Claude model gets the output format of its pydantic-ai profile
**Reason**: Replaced by `NativeOutput` vs `PromptedOutput` selection from `AnthropicModel.profile` inside `chat_structured`.
**Migration**: Use `NativeOutput(schema)` when `profile.supports_json_schema_output` is true, and `PromptedOutput(schema)` when it is false.

### Requirement: Copilot keeps the schema in the system message only
**Reason**: Replaced by `PromptedOutput(schema)` when provider is `copilot` (`github_copilot`), keeping `response_format` unset while letting `pydantic-ai` handle the prompted schema template.
**Migration**: Use `PromptedOutput(schema)` for Copilot calls so `response_format` is omitted.

## ADDED Requirements

### Requirement: Structured output uses NativeOutput when the model profile supports JSON-schema output
When executing `chat_structured`, the client SHALL select `NativeOutput(schema)` whenever the resolved pydantic-ai model profile sets `supports_json_schema_output` to true and the provider is not `copilot` or `github_copilot`, delegating provider wire formatting (`response_format` or `output_config.format`) and output validation retries to `pydantic-ai`.

#### Scenario: A refinement proposal to a native JSON-schema model
- **WHEN** `chat_structured` asks an OpenAI, gateway, Ollama, or capable Claude model for a `RefinementProposal`
- **THEN** the agent uses `NativeOutput(RefinementProposal)` and the provider receives its native JSON-schema constraint without a manual schema block added by `chat_structured`.

### Requirement: Structured output uses PromptedOutput when native JSON-schema output is unavailable
When the resolved pydantic-ai model profile does not support JSON-schema output, or when the configured provider is `copilot` or `github_copilot`, `chat_structured` SHALL select `PromptedOutput(schema)` so `pydantic-ai` prompts for the schema without sending a native `response_format` or `output_config.format` constraint.

#### Scenario: A refinement proposal through Copilot or an unprofiled model
- **WHEN** `chat_structured` asks the `copilot` provider or a Claude model with `supports_json_schema_output` disabled for a `RefinementProposal`
- **THEN** the agent uses `PromptedOutput(RefinementProposal)` and sends no native JSON-schema `response_format` or `output_config.format`.
