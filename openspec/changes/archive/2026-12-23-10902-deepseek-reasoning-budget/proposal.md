# Proposal: #10902

## Why
Tempo spans for `openrouter/deepseek/deepseek-v4.1-flash-1214` show 10 of 31 refine final-answer calls spending all 131,072 output tokens on reasoning with no answer (`class=output_cap`, exit 1). Successful refine calls used 2,026 to 32,096 reasoning tokens.

## What Changes
Set `reasoning_effort: medium` on all seven DeepSeek tasks (`stage`, `refine`, `refine_review`, `consolidate`, `implement`, `fix_checks`, `chat`) in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`. Add a test that fails if any DeepSeek task omits `reasoning_effort`.

## Capabilities
- `deepseek-reasoning-budget`: every DeepSeek task sets a reasoning effort budget.

## Impact
DeepSeek calls through the gateway receive `reasoning_effort: medium` via `gateway_reasoning_effort` (#9214), leaving output tokens for the answer. Local `qwen3.8:27b` tasks (`alternatives`, `intake`) remain unchanged.

## Feasibility
Confirmed in `src/devops_cli/ai/pydantic_ai_bridge.py` (`gateway_reasoning_effort`), `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, and `tests/k8s/test_k8s_configmap.py`.

## Existing Tool Considered
Uses the existing `reasoning_effort` setting and `gateway_reasoning_effort` forwarding (#9214). No new tool is needed.
