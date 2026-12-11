# Design

## Decisions

### 1. One function gives the sent effort, and the bridge and the key of a structured call use it

`gateway_reasoning_effort(model_str, ai_cfg)` in `src/devops_cli/ai/pydantic_ai_bridge.py` gives the effort for a model name and its configuration. It gives the effort of the task or of `ai` for a chat model of the gateway, and `None` for a decision model or a model of a different provider. `_resolve_remote_inferred_model` sends that value through `_send_task_reasoning_effort`. `_chat_cache_options` of `src/devops_cli/ai/client/unified.py` hashes that value only when `chat_structured` calls it with `bridge=True`, because only that call goes through the bridge. A `client.chat` call of a gateway chat model goes through the OpenAI-compatible driver of `src/devops_cli/ai/client/openai.py`, which sends no effort when `supports_reasoning` is false. Thus its key holds `None`. Thus the key of each call holds the effort that its request sends, and a `client.chat` call at a different effort takes the cached reply of the same request.

### 2. A model with `supports_reasoning` keeps its configured effort in the key

`_chat_cache_options` keeps the slot of a reasoning model as before: the configured `reasoning_effort`. The new value fills the slot only when `supports_reasoning` is false and the call is a `chat_structured` call. Thus the key of each call that the old code keyed correctly does not change.

### 3. A call with no effort keeps its key

When no task and no `ai` setting names an effort, `gateway_reasoning_effort` gives `None`, and the slot held `None` before. Thus each reply in the cache of the Service stays a hit for a call with no effort.

### 4. The import of the bridge in the key stays in the function

`_chat_cache_options` imports `gateway_reasoning_effort` in the function body. `src/devops_cli/ai/client/factory.py` imports `resolve_pydantic_ai_model` of the bridge in the same way, and `unified.py` imports `response_cache` and `spend` in the same way.

## Rejected alternatives

- **Hash the configured effort for each model.** A decision model of the gateway gets no effort, so its request does not change with the effort. This key makes a call at `high` miss the cached reply of the same request with no effort. Evidence: the test `test_a_decision_model_of_the_gateway_gets_no_task_reasoning_effort` fails on this key with 3 recorded requests where 2 are correct.
- **Copy the gateway rule into `_chat_cache_options`.** Two copies of one rule can disagree after a later change, and the disagreement is this defect. One function removes that risk.
- **Read the effort from the settings of the built model.** The cache key is made before the client builds a model, and a call that hits the cache builds none. The key must come from the configuration.

## Risks / Trade-offs

- [A set effort adds reasoning tokens and cost] → LiteLLM changes each of `low`, `medium` and `high` to `think: true` on an `ollama_chat/` route, so no level lowers the reasoning of a local route. An effort above the provider default, such as `high`, adds reasoning tokens on each gateway chat model of the task. `devops_cli_ai_tokens_total` by `type` measures the change.
- [A cached reply misses one time after a configuration names an effort] → This is the correct result: the model did not make that reply at the new effort. A call with no effort keeps its key.
