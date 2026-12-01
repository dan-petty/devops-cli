# Tasks

## 1. Give each accepted Claude name the Claude profile

Kind: behavior. Reads: `src/devops_cli/ai/pydantic_ai_bridge.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py`, `src/devops_cli/ai/models/claude_group.py`, `tests/ai/agents/test_pydantic_ai_concurrency.py`, `tests/ai/client/test_agent_factory.py`, `tests/ai/client/test_ai_gateway_base_url.py`, `tests/ai/client/test_gateway_caller_headers.py`, `tests/ai/client/test_roadmap_agent_run.py`, `tests/ai/models/test_gateway_call.py`, `tests/ai/models/test_pydantic_ai_ollama.py`, `tests/ai/test_jev.py`, `tests/ai/test_jev_gateway_route.py`, `tests/ai/test_jev_one_model_many_requests.py`, `tests/ai/test_pydantic_ai_workflows.py`, `tests/http/test_http_egress.py`, `tests/roadmap/implement/test_roadmap_implement_step_output_cap.py`, `tests/roadmap/stage/test_roadmap_stage_ready_jev.py`, `tests/roadmap/test_jev_completeness.py`, `tests/roadmap/test_jev_completeness_eval.py`, `tests/telemetry/test_library_spans.py`. Changes: `src/devops_cli/ai/pydantic_ai_bridge.py`, `tests/ai/test_pydantic_ai_profiles_and_providers.py`.
Adds: `_is_claude_group_name`

- [x] 1.1 In `tests/ai/test_pydantic_ai_profiles_and_providers.py`, add a parametrized test that calls `resolve_pydantic_ai_model` with provider `gateway` for `claude-sonnet-5-5`, `anthropic/claude-sonnet-5-5` and `litellm:claude-sonnet-5-5`. Assert equal `supports_forced_tool_choice` False, `max_tokens` of `CONST_AI_CLAUDE_GROUP_MAX_OUTPUT_TOKENS` and `parallel_tool_calls` False. Add a test that `anthropic/claude-sonnet-5-5` sends `tool_choice` `auto`, and a test that `openai/gpt-4o` keeps `supports_forced_tool_choice` True and no `max_tokens`. Add a test that `anthropic:claude-sonnet-5-5` under provider `anthropic` gets no request settings of the Claude group: `takes_cache_breaks` of `src/devops_cli/ai/models/claude_group.py` is False, and the model settings hold no `max_tokens` and no `parallel_tool_calls`. Do not assert its `supports_forced_tool_choice`: the Anthropic profile of pydantic-ai sets it to False for this model, with and without this change. The tests for `anthropic/claude-sonnet-5-5` fail before the change
  - Verification: `$ uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py` fails on the base
- [x] 1.2 In `src/devops_cli/ai/pydantic_ai_bridge.py`, add `_is_claude_group_name(name)`. It takes the text after the first colon, takes the text after the last `/`, and returns whether it starts with `claude-`. Remove `_CLAUDE_GROUP_NAME_PREFIX`. In `_resolve_remote_inferred_model`, replace `name.startswith(_CLAUDE_GROUP_NAME_PREFIX)` with `_is_claude_group_name(name)`. Keep the `to_gateway` gate and `_claude_group_model` unchanged, so the gateway gets the full route
  - Verification: `$ uv run devops ci test tests/ai/test_pydantic_ai_profiles_and_providers.py` passes

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
