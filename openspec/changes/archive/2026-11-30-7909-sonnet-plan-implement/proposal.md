# Proposal: #7909

## Why

The owner decided on 2026-11-30 to run the plan and implement jobs of the Service on Claude Sonnet 5.5. The Service config names DeepSeek V4.1 Flash for them.

## What Changes

- `k8s/devops/configmap.yaml` names `claude-sonnet-5-5` for the tasks `stage`, `stage_review`, `fix_plan`, `fix_plan_review`, `implement` and `implement_split`.
- The one tier of each step class of `roadmap.implement.ladder` is `claude-sonnet-5-5`.
- The sandbox copy and the documents that name these models change with it.

## Capabilities

- Modified: `roadmap-service-deployment`.

## Impact

- The prompts of these jobs, with repository code, go to Anthropic. A failed call goes to `deepseek-v4.1-flash-1017` through the gateway fallback.
- Cost: at the token volume of the 7 days to 2026-11-30 and a 96% cache rate, about 140 USD each day (stage about 125, implement about 15). On DeepSeek the two jobs cost about 4 USD each day.
- The alerts `ClaudeSpendDailyHigh` (15 USD) and `HostedSpendDailyHigh` (25 USD) fire at that spend. This change keeps their thresholds.
- Each other job keeps its model and each limit.

## Feasibility

Live calls through the gateway on 2026-11-30, with fallbacks off for the agent, cache and long reply calls:

- A pydantic-ai agent on `claude-sonnet-5-5` made one tool call and gave a structured reply.
- A second request read 12,373 of 12,411 input tokens from the cache.
- A reply with no `max_tokens` ended normally at 6,873 output tokens.
- The split call of the jobs (`ask_split`) returned a valid `StageSplit`.

## Existing Tool Considered

The LiteLLM gateway already serves the group, and the settings `ai.tasks` and `roadmap.implement.ladder` already select a model. The change needs no new code.
