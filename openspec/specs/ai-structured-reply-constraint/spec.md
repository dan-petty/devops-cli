# ai-structured-reply-constraint Specification

## Purpose
Which constraint each provider gets for a structured reply of `chat_structured`, in which form, and which provider keeps the schema in the system message only.

## Requirements

### Requirement: An agent with a tool output sends tool choice auto to a Claude group
An agent with a tool output and no text output SHALL send `tool_choice: "auto"` and its tool list to each accepted name of a Claude group of the gateway, that is a route whose last path segment starts with `claude-`, because the provider API refuses a forced tool choice for the model. It SHALL send `tool_choice: "required"` to every other model.

#### Scenario: The stage planner on a Claude group
- **WHEN** an agent with a tool output runs on `claude-sonnet-5-5` through the gateway
- **THEN** the request body has `tool_choice` `auto` and offers the tool `final_result`

#### Scenario: A provider-prefixed Claude name
- **WHEN** the same agent runs on `anthropic/claude-sonnet-5-5` through the gateway
- **THEN** the request body has `tool_choice` `auto` and offers the tool `final_result`

#### Scenario: A model that is not a Claude group
- **WHEN** the same agent runs on `devops-chat` through the gateway
- **THEN** the request body has `tool_choice` `required`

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
