# Proposal

## Why

Reasoning tokens are most of the hosted output of the roadmap jobs, and no setting changes that today: over the 7 days to 2026-12-09, reasoning was 48.9M of 61.2M hosted completion tokens (80%), about 11.5 USD at the output price of the dated DeepSeek deployment (#9214). The setting `reasoning_effort` of a task under `ai.tasks` (`src/devops_cli/config/settings.py:841-842`) never reaches a DeepSeek call through the gateway. `_claude_group_model` writes `openai_reasoning_effort` only for a Claude group (`src/devops_cli/ai/pydantic_ai_bridge.py:152-153`, #7974). `_structured_model_settings` writes the unified `thinking` only when `enable_thinking` is true (`src/devops_cli/ai/client/structured.py:168-170`), and no caller of `chat_structured` sets it. pydantic-ai drops a unified `thinking` value for a model profile that has no thinking support (`Model._thinking_applies`), and the profile of the gateway route `openrouter/deepseek/deepseek-v4.1-flash-1017` reports `supports_thinking: False`. `DEFAULT_AI_REASONING_EFFORT` is `None` (`src/devops_cli/config/defaults.py:120`) and `k8s/devops/configmap.yaml` sets no task effort, so each roadmap job call reasons at the provider default while the gateway configuration expects the caller to set the effort.

## What Changes

- `resolve_pydantic_ai_model` sets `openai_reasoning_effort` on the settings of each gateway chat model from the resolved task `reasoning_effort`, which reaches it as `settings.ai.reasoning_effort` because `config_model` and `get_task_model` already pass the task configuration. A structured call and an agent run then take the setting from the model, so `src/devops_cli/ai/client/structured.py` and `build_agent` need no new branch.
- Delete the `effort` argument of `_claude_group_model` and its conditional settings write; the same merge covers the Claude group.
- Send no `reasoning_effort` field when neither the task nor `ai.reasoning_effort` sets an effort, so the model keeps its provider default. The change adds no global low effort and no `thinking=False`.
- Add the tests of the request body of a `chat_structured` call and of a `build_agent` run for a task with `ai.tasks.refine.reasoning_effort: low`, for the same task with no effort, and for a task effort over a global effort, in `tests/ai/test_pydantic_ai_profiles_and_providers.py`. The test `test_a_claude_group_is_sent_the_reasoning_effort_of_its_task` of #7974 stays and passes.
- The graded trial that sets `reasoning_effort` under the `refine`, `refine_review` and `alternatives` tasks of `k8s/devops/configmap.yaml` is not part of this pull request: it starts after the release that ships this change, and `tasks.md` holds it under Workflow follow-up. The change sends the effort, and the trial decides whether a value stays.

The behavior is observable: the body of a request that the CLI sends to the gateway changes. The change therefore carries a spec delta on `ai-gateway-routing`, whose requirement for the Claude group becomes the requirement for each gateway chat model.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-gateway-routing`: the requirement `A request to a Claude group sends the reasoning effort of its task` becomes `A request to a gateway chat model sends the reasoning effort of its task`, so the setting reaches a structured call and an agent run on every gateway chat model and reaches no model of a direct provider.

## Impact

- `src/devops_cli/ai/pydantic_ai_bridge.py`: `_claude_group_model` loses its `effort` parameter, and `_resolve_remote_inferred_model` merges the task effort into the chat model of a gateway group before `_gateway_call_model` wraps it.
- `tests/ai/test_pydantic_ai_profiles_and_providers.py`: three new tests beside the Claude group test of #7974.
- No command, option, message, manifest, dependency or prompt changes. `docs/ENV_VARS.md` and `docs/CONFIGURATION.md` already describe `ai.tasks.<task>.reasoning_effort`, so no generated document changes.
- The cluster trial and its revert are post-merge steps, because a value changes the quality of the output and must be graded first.

## Feasibility

The premise holds against the real system: pydantic-ai 2.80.0 in this checkout (the issue names 2.79), its source, and a probe of the bridge at the test HTTP seam.

- A gateway request for `deepseek-v4.1-flash-1017` with `ai.reasoning_effort: low` sends no `reasoning_effort`, and the same request for `claude-sonnet-5-5` sends `"reasoning_effort": "low"` through the Claude group path of #7974. Probe output of the two routes, one request each.
- A merged `openai_reasoning_effort: low` on the settings of the chat model reaches the request body as `"reasoning_effort": "low"`. The same write on the wrapper of a gateway call reaches nothing, because `GatewayCallModel.settings` merges its own defaults with `wrapped.settings` (`src/devops_cli/ai/models/gateway.py:118-121`).
- A unified `thinking` value of `low` and of `true` sends nothing on the same route: its profile reports `supports_thinking: False`, and `Model._thinking_applies` (`pydantic_ai/models/__init__.py:1940-1947`) drops the value before the adapter sees it.
- `OpenAIChatModel._translate_thinking` (`pydantic_ai/models/openai/_chat_model.py:486-505`) returns an explicit `openai_reasoning_effort` with no profile check, and the request sends it at `:627`.
- A census of the models that `k8s/devops/configmap.yaml` names: 3 distinct routes (`openrouter/deepseek/deepseek-v4.1-flash-1017`, `local/qwen3.8:27b`, `local/qwen3-embedding:0.6b`), each resolved to a `GatewayCallModel`, and 0 of the 3 carries `openai_reasoning_effort` with the task effort set. The 10 tasks of the ConfigMap name one of those routes or inherit `ai.model`. The set of names that a user may configure is open, and the one merge site covers it.
- The premise holds, so the change needs no re-scope.

## Existing Tool Considered

pydantic-ai (https://deps.dev/pypi/pydantic-ai, MIT, active on 2026-12-09) covers the need with `OpenAIChatModelSettings.openai_reasoning_effort`, the setting that the Claude group path already uses (#7974) and that `OpenAIChatModel._translate_thinking` sends as `reasoning_effort` with no profile check. The alternatives check of the issue body reaches the same verdict, and it lists the searches behind it. The bridge only passes the task value into the settings of the model, so this change builds nothing that pydantic-ai already does.

Internal code the change deletes: the `effort` parameter and the `if effort:` settings write of `_claude_group_model` (`src/devops_cli/ai/pydantic_ai_bridge.py:129-153`), and the argument at its one call site (`src/devops_cli/ai/pydantic_ai_bridge.py:222-225`).

The change fits one pull request: one module, one test file and one spec delta. The trial of `k8s/devops/configmap.yaml` starts after the release.
