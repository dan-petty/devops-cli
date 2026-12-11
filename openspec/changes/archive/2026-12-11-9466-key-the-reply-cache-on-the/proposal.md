# Proposal: #9466

## Why

Since #9367 (issue #9214), the bridge sends the task reasoning effort to each gateway chat model that is not a decision model (`_send_task_reasoning_effort` in `src/devops_cli/ai/pydantic_ai_bridge.py`). But the reply cache key holds the effort only when `supports_reasoning` is true (`_chat_cache_options` in `src/devops_cli/ai/client/unified.py`). The default of `supports_reasoning` is false, and the Service configuration does not set it.

Thus the key and the request do not agree. A `chat_structured` call at the effort `low` gets the cached reply of the same call with no effort, and the reverse also occurs. `chat_structured` uses the cache by default, and the cache keeps a reply for 7 days (`DEFAULT_LLM_CACHE_TTL_SECONDS` of `src/devops_cli/config/defaults.py:195`). The refine proposal call (`src/devops_cli/roadmap/refine/refine.py:5766`) uses it. This makes the requirement `Reply cache key includes request sampling` of `ai-model-sampling` false for a gateway call.

The defect is latent now, because no setting names an effort. The Workflow follow-up trial of #9214 sets `reasoning_effort: low` for `refine`, `refine_review` and `alternatives`. With this defect, the trial can grade replies that the model made at a different effort. Thus this change must merge before that trial starts.

## What Changes

- A new function `gateway_reasoning_effort(model_str, ai_cfg)` in `src/devops_cli/ai/pydantic_ai_bridge.py` gives the effort that a request sends. For a chat model of the gateway (provider `gateway`, or a name with a gateway prefix), it gives the effort of the task or of `ai`. For a decision model, a model of a different provider, or a configuration with no effort, it gives `None`.
- The bridge sends that value: `_send_task_reasoning_effort` takes the effort, not the configuration.
- `_chat_cache_options` in `src/devops_cli/ai/client/unified.py` hashes that value in the `reasoning_effort` slot when `supports_reasoning` is false and `chat_structured` calls it with `bridge=True`. Thus the key of a structured call holds the effort that the bridge sends. A `client.chat` call does not go through the bridge, and its driver sends no effort, so its key holds `None` as before. The key of a call with no effort does not change, because the slot holds `None` as before.
- Three new tests in `tests/ai/test_pydantic_ai_profiles_and_providers.py`: one for the cache key of a structured call at different efforts, one for the cache key of a `client.chat` call at different efforts, and one for a decision model of the gateway.

The behavior is observable: a call at a different effort now sends its own request. The change therefore carries a spec delta on `ai-model-sampling` and on `ai-gateway-routing`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-model-sampling`: the new requirement `Reply cache key holds the sent reasoning effort` names the effort that the key holds. It is the configured effort for a model with `supports_reasoning`. For a chat model of the gateway, it is the effort that the bridge sends for a `chat_structured` call, and `None` for a `client.chat` call.
- `ai-gateway-routing`: the requirement `A request to a gateway chat model sends the reasoning effort of its task` gets the scenario `A decision model of the gateway`.

## Impact

- `src/devops_cli/ai/pydantic_ai_bridge.py`: the new public function `gateway_reasoning_effort`, and `_send_task_reasoning_effort` takes an effort.
- `src/devops_cli/ai/client/unified.py` and `src/devops_cli/ai/client/structured.py`: `_chat_cache_options` takes the keyword `bridge`, and hashes the effort that `gateway_reasoning_effort` gives only for a `chat_structured` call.
- `tests/ai/test_pydantic_ai_profiles_and_providers.py`: three new tests and two helpers that the tests of #9214 share.
- A set effort can add reasoning tokens. LiteLLM changes each of `low`, `medium` and `high` to `think: true` on an `ollama_chat/` route. An effort above the provider default adds reasoning on each gateway chat model of the task. The squash message of #9367 does not say this.
- No command, option, message, manifest, dependency or prompt changes. A cached reply of a call with no effort keeps its key.
- #9465 (a `Literal` type for `reasoning_effort`) is a different change.

## Feasibility

The premise holds against this checkout, with pydantic-ai 2.80.0 and the web fake of the gateway. No request goes to a model provider.

- On `origin/main`, two `chat_structured` calls of the task `refine` with the cache on send 1 request for each of the pairs none then `low`, `low` then none, and `low` then `high`. The new test fails with `assert ['no key'] == ['no key', 'low']`, `assert ['low'] == ['low', 'no key']` and `assert ['low'] == ['low', 'high']`.
- On `origin/main`, `_chat_cache_options` gives the same options for the configuration with no effort and for the configuration with `low`: `'reasoning_effort': None`.
- The review of #9367 found the defect as its must-fix, and two skeptic agents confirmed it with a probe: 4 of 4 pairs with a changed effort sent 1 request.
- A cache key that holds the configured effort for each model is not correct: a decision model of the gateway gets no effort, so a call at `high` then misses the cached reply of the same request. The decision-model test fails on that key with 2 chat requests where 1 is correct.

## Existing Tool Considered

The reply cache of `src/devops_cli/ai/response_cache.py` and the model settings of pydantic-ai (https://deps.dev/pypi/pydantic-ai, MIT) already do the work. The change adds no cache and no request path. It moves one rule, which effort a request sends, into one function that the bridge and the cache key both call. An open tool cannot replace a rule that joins two parts of this project.
