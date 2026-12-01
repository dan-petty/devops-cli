## ADDED Requirements

### Requirement: Each accepted name of a Claude group gets the same request profile
The CLI SHALL give the Claude request profile and the Claude request settings to each accepted name of a Claude group of the gateway, whether the name is the alias, a provider-prefixed name or a gateway-prefixed name. The CLI MUST NOT give them to a gateway route that is not a Claude group, nor to a model of a direct provider.

#### Scenario: A provider-prefixed Claude name
- **WHEN** a model of `anthropic/claude-sonnet-5-5` is resolved with provider `gateway` and a gateway URL
- **THEN** the model has `supports_forced_tool_choice` false, `max_tokens` of 32000 and `parallel_tool_calls` false

#### Scenario: Alias and provider-prefixed name agree
- **WHEN** `claude-sonnet-5-5` and `anthropic/claude-sonnet-5-5` are resolved with provider `gateway` and a gateway URL
- **THEN** the two models have equal `supports_forced_tool_choice`, `max_tokens` and `parallel_tool_calls` values

#### Scenario: An OpenAI route on the gateway
- **WHEN** a model of `openai/gpt-4o` is resolved with provider `gateway` and a gateway URL
- **THEN** the model has `supports_forced_tool_choice` true and no `max_tokens` setting

#### Scenario: A direct Anthropic provider
- **WHEN** a model of `anthropic:claude-sonnet-5-5` is resolved with provider `anthropic`
- **THEN** the model takes no cache break and has no `max_tokens` or `parallel_tool_calls` setting, and its profile is the profile of the Anthropic provider
