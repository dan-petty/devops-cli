# Design

## Decisions

- **Detect a Claude group by the last path segment of the route: strip the text before the first colon, take the text after the last `/`, and compare it with `claude-`.**: One rule covers the bare alias, the provider-prefixed name and the gateway-prefixed name. The gateway still gets the full route unchanged.
- **Keep the gateway-only gate `to_gateway` for the Claude profile.**: The profile exists because the gateway maps the request to Anthropic. The issue reproduces the defect with `ai.provider: gateway` only.
- **Reuse `_claude_group_model` for each matched name with no change to the profile or the settings.**: The alias and the provider-prefixed name then get the same profile, `max_tokens` and `parallel_tool_calls` by construction.

## Rejected alternatives

- **List each accepted alias in a constant.**: `CONST_AI_GATEWAY_HOSTED_MODELS` in src/devops_cli/config/constants.py:3429 already lists names. A second list drifts from it and needs a code change for each new alias.
- **Read the LiteLLM cost map at run time.**: The alternatives block of the issue says the map does not map gateway aliases such as claude-sonnet-5-5, and it adds a data dependency to model resolution.
- **Apply the Claude profile under every provider.**: `src/devops_cli/ai/pydantic_ai_bridge.py:def _resolve_remote_inferred_model` gates the profile on `to_gateway`, and the issue gives no failure outside the gateway path.

## Security

The change decides the request profile from the model name only. No new host, credential or egress path appears: the gateway still gets the full route at the same gateway URL, and the provider factory keeps `gateway_caller` and the private-network setting. A person must confirm that a name with a `claude-` last segment is a Claude model on the gateway. The tests for `anthropic/claude-sonnet-5-5`, `openai/gpt-4o` and the direct provider `anthropic` in `tests/ai/test_pydantic_ai_profiles_and_providers.py` fail if the profile leaks to another route or provider.
