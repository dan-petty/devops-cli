# Proposal

## Why

Issue #7910: the bridge gives the Claude request profile only to the route `claude-...`. A provider-prefixed name such as `anthropic/claude-sonnet-5-5` gets no profile, so a Claude model answers 400 to a forced tool choice, cuts replies at 4096 tokens and gets joined tool arguments.

## What Changes

- Replace the prefix test `_CLAUDE_GROUP_NAME_PREFIX` in `src/devops_cli/ai/pydantic_ai_bridge.py:def _resolve_remote_inferred_model` with a new helper `_is_claude_group_name`. The helper tests the last path segment of the route for `claude-`.
- Add tests in `tests/ai/test_pydantic_ai_profiles_and_providers.py` for the names `anthropic/claude-sonnet-5-5` and `litellm:claude-sonnet-5-5`, for the agreement of the profile with the alias, and for `openai/gpt-4o` and the direct provider `anthropic`.
- Modify the requirement `An agent with a tool output sends tool choice auto to a Claude group` of `ai-structured-reply-constraint`, and add one requirement to `ai-gateway-routing`, so that each accepted name of a Claude group gets the same profile and settings.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-gateway-routing`: Each accepted name of a Claude group gets the same request profile
- `ai-structured-reply-constraint`: An agent with a tool output sends tool choice auto to a Claude group

## Impact

- Code: `src/devops_cli/ai/pydantic_ai_bridge.py`
- Tests: `tests/ai/test_pydantic_ai_profiles_and_providers.py`

## Feasibility

- Premise confirmed from the probe line `_resolve_remote_inferred_model` is defined at src/devops_cli/ai/pydantic_ai_bridge.py:154:def _resolve_remote_inferred_model(model_str: str, active_settings: Settings) -> Any:` and from `search_code({"text":"_CLAUDE_GROUP_NAME_PREFIX"})`, which returned two hits: `src/devops_cli/ai/pydantic_ai_bridge.py:43:_CLAUDE_GROUP_NAME_PREFIX = "openai-chat:claude-"` and `src/devops_cli/ai/pydantic_ai_bridge.py:186: elif to_gateway and name.startswith(_CLAUDE_GROUP_NAME_PREFIX):`. No other file uses the prefix, so the plan changes only that file.
- The context code of `src/devops_cli/ai/pydantic_ai_bridge.py:def _model_prefix_and_target` returns the whole name as the route under provider `gateway`. `src/devops_cli/ai/pydantic_ai_bridge.py:def _resolve_remote_provider_endpoint` makes it `openai-chat:<route>`. So `anthropic/claude-sonnet-5-5` becomes `openai-chat:anthropic/claude-sonnet-5-5`, which the prefix test does not match.
- A resolve with no request on `origin/main` at release 0.269.0 (pydantic-ai 2.77.0) showed that `anthropic/claude-sonnet-5-5` on the gateway has `supports_forced_tool_choice` True and no `max_tokens`. It showed that `anthropic:claude-sonnet-5-5` with provider `anthropic` is an `AnthropicModel` with `supports_forced_tool_choice` False, from the profile of pydantic-ai, and no settings. So the acceptance criterion of the issue for the direct provider holds for the settings only. The scenario of this plan tests the settings and the cache break.
- Staged constant: `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` is `32_000` at src/devops_cli/config/constants.py:3595 (probe line: `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS: Final[int] = 32_000`). The plan creates no new constant.
- `read_file({"path":"tests/ai/test_pydantic_ai_profiles_and_providers.py","start_line":500,"end_line":530})` showed `tests/ai/test_pydantic_ai_profiles_and_providers.py:def test_a_claude_group_profile_allows_no_forced_tool_choice`, which resolves `claude-sonnet-5-5` with `resolve_pydantic_ai_model` and reads `profile`. It also showed `_planner_tool_choice` and the fixture `remote_bridge`. The new tests follow these shapes.
- `read_spec({"capability":"ai-structured-reply-constraint","requirement":"An agent with a tool output sends tool choice auto to a Claude group"})` showed that the base requirement says `a Claude group of the gateway` and holds two scenarios. The plan modifies it and keeps both scenarios.
- Function precondition: `resolve_pydantic_ai_model` needs a settings object, the class `src/devops_cli/config/settings.py:class Settings`, with `ai.provider` set to `gateway` and a gateway URL. The helper `_remote_settings` of the test module builds it. The call needs no checkout, no client of a service and no network, because the tests double the HTTP edge.
- No new command, program or runner tool is introduced. The verify command is `uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py`; `uv`, `python` and `pytest` are in the image tools list of the runner.
- The plan changes no prompt and no check of the stage job, so it needs no `devops roadmap eval` run. The plan changes no `stage_change.py` code.
- First check at implementation: `uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py` must fail on the new tests before the change and pass after it. Not checked: the live behavior of a real gateway.

## Existing Tool Considered

BerriAI/litellm is in use, and its cost map does not map gateway aliases or wire the project's request profile or retry wrapper, as the alternatives block records. The change adds a small name test of about 10 lines to the bridge. It deletes the internal constant `_CLAUDE_GROUP_NAME_PREFIX`.

## Dependencies

None.
