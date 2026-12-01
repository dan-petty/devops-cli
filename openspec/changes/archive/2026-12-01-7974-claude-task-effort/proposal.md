# Proposal: #7974

## Why

The owner decided on 2026-11-30 that each job of the Service that uses Claude Sonnet runs at the reasoning effort `high`. The pydantic-ai bridge sent no effort to a gateway group, and a ladder tier of the implement job took the settings of no task. So the effort was the default of the vendor.

## What Changes

- The model of a Claude group sends the reasoning effort of its task.
- A ladder tier takes the settings of the task `implement`.
- The Service config sets `reasoning_effort: high` on the six plan and implement tasks.

## Capabilities

- Modified: `ai-gateway-routing`, `roadmap-service-deployment`.

## Impact

- Sonnet 5.5 takes the effort `high` when a request names none, so these jobs already ran at it. The change makes the value a choice of the config.
- With an effort, LiteLLM sends `thinking` adaptive with a summary and `output_config.effort`. A reply can then hold a thinking part.
- The split call of the jobs sends no effort, because it turns thinking off in the request. The model then takes its default.

## Feasibility

On 2026-11-30 the transform endpoint of the gateway showed that a request with no effort holds no `thinking` and no `output_config`, and a request with `reasoning_effort: high` holds `output_config.effort: high`. An agent run on `claude-sonnet-5-5` with `openai_reasoning_effort` `high` made 3 tool calls, gave its answer and read its history from the cache.

## Existing Tool Considered

pydantic-ai sends `openai_reasoning_effort` as `reasoning_effort`, and LiteLLM maps it to the Anthropic field. The change passes the setting on.
