# Design

## Context

See `proposal.md` - Why for the measurement and the gap. The parts of the current tree that shape the approach:

- `resolve_pydantic_ai_model` reaches `_resolve_remote_inferred_model`, which builds one model per request of a name and, under `to_gateway`, wraps a chat model in `GatewayCallModel` (`src/devops_cli/ai/pydantic_ai_bridge.py:181-265`).
- `config_model` and `get_task_model` resolve a task with `AIConfig.for_task`, which copies the field of the task over the field of `ai` (`src/devops_cli/config/settings.py:1257-1286`). The bridge therefore already reads the task `reasoning_effort` as `settings.ai.reasoning_effort`.
- `GatewayCallModel.settings` is a read-only property that merges its own defaults (`request_timeout`, `max_retries`, `max_tokens`) with `wrapped.settings` (`src/devops_cli/ai/models/gateway.py:118-121`). A write to the settings of the wrapper is lost.
- `_claude_group_model` is the one site that sets `openai_reasoning_effort` today, from an `effort` argument that only its own branch passes (`src/devops_cli/ai/pydantic_ai_bridge.py:129-160`).

## Goals / Non-Goals

**Goals:**

- The task `reasoning_effort` reaches the request body of every gateway chat model, for a structured call and for an agent run, through one site.
- A task or a configuration with no effort sends no field, so the provider default stays for each call as it is today.
- The Claude group keeps the behavior of #7974 with no argument of its own.

**Non-Goals:**

- No value is chosen for a job. The trial decides it, after the release, with grades and the reasoning share as the measure.
- The path of a direct provider is unchanged: the change sets no effort on a model of `openai`, `anthropic`, `copilot` or Ollama, and Ollama keeps its own `reasoning_effort` argument (`src/devops_cli/ai/pydantic_ai_bridge.py:268-284`).
- The legacy OpenAI-compatible driver (`LLMClient.chat`, `src/devops_cli/ai/client/unified.py:591`) is unchanged: the issue names the pydantic-ai bridge.

## Decisions

### 1. The merge sits in `_resolve_remote_inferred_model`, on the chat model, before the wrapper

`_resolve_remote_inferred_model` is the one function that builds each gateway chat model, and the Claude group already sets the same key there (#7974). The helper writes the setting on the model that `_gateway_call_model` wraps, not on the wrapper: the wrapper's `settings` property merges `wrapped.settings` and has no setter, so a write on the wrapper reaches no request (see `## Rejected alternatives`). The order is: build the model, set the effort, wrap it in `GatewayCallModel`, set `served_by`.

### 2. The effort is a merged setting, not a new argument or a run setting

The setting goes through `pydantic_ai.settings.merge_model_settings`, which the gateway wrapper already uses. A structured call passes its own `model_settings` per run (`src/devops_cli/ai/client/structured.py:304-312`) and an agent run passes none, so a per-run setting would need a branch at each of the two callers. A model setting is read by both.

### 3. Nothing is sent when no effort is set

`DEFAULT_AI_REASONING_EFFORT` stays `None` (`src/devops_cli/config/defaults.py:120`). The helper returns before it writes a key when `ai_cfg.reasoning_effort` is empty, so a request body holds no `reasoning_effort` key and the model keeps its provider default. A global low effort would change the quality of every structured call with no measurement behind it.

### 4. The merge is not gated on the profile or on `supports_reasoning`

A gate on thinking support would block the fix: the profile of the target route reports `supports_thinking: False`. A gate on `ai.supports_reasoning` would block it too, because that setting defaults to `False` (`DEFAULT_AI_SUPPORTS_REASONING` of `src/devops_cli/config/defaults.py`) and the issue names the gateway configuration, not the client, as the owner of the effort. `openai_reasoning_effort` is the setting that pydantic-ai sends with no profile check, and only a task that sets an effort sends it.

### 5. The trial is a post-merge step, and its measure is the metric

The change ships the mechanism only. The value is set in `k8s/devops/configmap.yaml` after the release, in a pull request that passes `uv run pre-commit run kubeconform --hook-stage manual --all-files`, and it stays only while the grades hold. The measure is `devops_cli_ai_tokens_total`, not the `tokens=` field of a job result, which adds reasoning tokens to completion tokens that already hold them. `devops roadmap eval grades --by effort` groups the grades by the effort of each job (`GradeBy.EFFORT` of `src/devops_cli/roadmap/job_grade_report.py:161-164`), so one window holds the range before and during the trial.

## Rejected alternatives

- **Set the effort in each caller.** `chat_structured` and `build_agent` would each need a branch: `run_structured_output` builds `model_settings` per run (`src/devops_cli/ai/client/structured.py:304-312`), and `build_agent` sets none (`src/devops_cli/ai/client/factory.py:321-375`). Two implementations of one rule, and a third caller that forgets it sends nothing. Evidence: the two call sites and their different shapes.
- **Send the unified `thinking` value.** pydantic-ai drops it for the target profile. Probe output of one gateway request on `deepseek-v4.1-flash-1017`: `{'thinking': 'low'} -> body reasoning_effort = None` and `{'thinking': True} -> body reasoning_effort = None`, while the same model's profile prints `supports_thinking: False`; `Model._thinking_applies` (`pydantic_ai/models/__init__.py:1940-1947`) is the check that drops it.
- **Write the setting on the wrapper of a gateway call.** Probe output: the same merged `openai_reasoning_effort: low` written to `GatewayCallModel._settings` leaves the body with `reasoning_effort = None`, and written to `model_obj.wrapped._settings` it sends `"reasoning_effort": "low"`. `GatewayCallModel.settings` (`src/devops_cli/ai/models/gateway.py:118-121`) is a property with no setter.
- **Set a global low effort as the default.** `DEFAULT_AI_REASONING_EFFORT` is `None` (`src/devops_cli/config/defaults.py:120`). A low default would change the quality of every structured call of every job at once, with no grade to compare, and the issue asks for the opposite: send nothing when no effort is set.
- **Keep the `effort` argument of `_claude_group_model` beside the merge.** Two writers of one key on one model: the argument, which only the Claude branch fills, and the merge, which fills it for every gateway chat model. The argument adds a parameter and a conditional write that the merge makes dead (`src/devops_cli/ai/pydantic_ai_bridge.py:152-153`).

## Risks / Trade-offs

- [A gateway route whose provider refuses `reasoning_effort` fails its calls] → Only a task that sets an effort sends it, and the trial sets it on the three DeepSeek tasks of the ConfigMap. A failed call shows in the job result and in `devops roadmap eval grades`, and the pull request that removes the three values reverts it.
- [A low effort lowers the quality of a job with no sign in the grade] → The trial keeps a value only when the grade range of `refine` and `alternatives` is at or above the range before it, over at least 30 attempts each, and when the reasoning share of the `refine` row is below 0.80.
- [The saving looks larger than it is] → Measure `devops_cli_ai_tokens_total` by `type`; the `tokens=` field of a job result counts reasoning tokens inside completion tokens.
- [The setting reaches a route that is not a chat model] → The merge runs only in `_resolve_remote_inferred_model` under `to_gateway`, and it skips the decision model (`_is_jev_decision_name`). An embedding goes through its own engine, not through this function.

## Migration Plan

1. Merge the change. No setting changes with it, so no request body changes: every task still sends no `reasoning_effort`.
2. After the release that holds it, a pull request sets `reasoning_effort: low` under `ai.tasks.refine`, `ai.tasks.refine_review` and `ai.tasks.alternatives` of `k8s/devops/configmap.yaml`.
3. Measure the reasoning share of the `refine` row and the grade ranges, as `tasks.md` writes them.
4. Keep the values, or remove them in a second pull request. Rollback is the removal of the three keys; the bridge sends nothing when no task sets an effort.

## Open Questions

- Should `ai.reasoning_effort` take a value for every gateway chat model after the trial measures a saving? The trial answers it with grades and the reasoning share of one window, and no spec, approach or task of this change depends on the answer.
