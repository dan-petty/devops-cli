# Proposal: #11153

## Why
The owner decided on 2026-12-23 that the plan and implement jobs of the Service take bug items only, and that the stage job plans with Claude Sonnet 5.6 through the LLM gateway (#11153). The Service config still takes security items and plans with DeepSeek, and the alert `ClaudeSpendDailyHigh` does not see the spend of Sonnet 5.6.

## What Changes
- Both ConfigMaps name `type=bug` and no other type in `roadmap.stage.filter` and `roadmap.implement.filter`.
- `ai.tasks.stage` names `anthropic/claude-sonnet-5-6` with `context_window` 200000 and `reasoning_effort` `medium`. No other task changes.
- `ClaudeSpendDailyHigh` sums the spend of Sonnet 5.5 and Sonnet 5.6. The threshold stays 15 USD a day.
- `CONST_AI_GATEWAY_HOSTED_MODELS` holds the two names of Sonnet 5.6, so the spend ledger does not count a call with no server name as local.
- SECURITY.md rule 13 names the new group and the text that goes to Anthropic.

## Capabilities
- Modified: `ai-spend-alerts`, `deepseek-reasoning-budget`, `roadmap-service-deployment`, `roadmap-implement-job/selection`.

## Impact
- The change must merge only after the gateway serves the group (dan-petty/homelab#2087). Before that, each stage call fails.
- Prompts of the stage job, which can hold private repository text, go to Anthropic. When the fallback answers, they go to OpenRouter as before.
- The filter does not lower the spend: each of the 26 last plans before 2026-12-23 was a plan of a bug item.
- A plan costs about 2 USD. The 26 plans came in 1.7 days, so the stage job can cost about 30 USD a day, and `ClaudeSpendDailyHigh` then fires each day.
- The change fits one pull request.

## Feasibility
Checked on 2026-12-23:
- LiteLLM 1.115.0 with the group of dan-petty/homelab#2087 and a mock provider took the requests of both stage engines. Each request had at most 4 cache marks, `tool_choice` `auto` and no sampling field.
- The engine `coder` replays no thinking block through the gateway, so the clear of old tool results does not break the history check of Sonnet 5.6.
- The Kilo CLI 7.8.40 sends the model, `max_tokens` 32000 and no effort. Sonnet 5.6 then uses its default effort, `medium`.
- The installed `genai-prices` holds the price of `claude-sonnet-5-6`.

## Existing Tool Considered
The settings `ai.tasks` and `roadmap.*.filter`, the LiteLLM gateway and Prometheus cover the change. No code path is added, and no internal code is deleted.
