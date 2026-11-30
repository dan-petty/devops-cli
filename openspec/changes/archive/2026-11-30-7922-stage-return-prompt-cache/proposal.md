# Proposal: #7922

## Why

On a Claude gateway group, each gate return of a stage plan wrote the whole plan request into the prompt cache again. A return adds `previous` and `problem` to the same user message, and Anthropic reuses a cached prefix only up to a cache break.

## What Changes

- A plan run of a Claude model sends the request as two text parts with a cache break after the part that every return repeats. The joined text is the request, so the prompt does not change.
- The model of a Claude group turns the break into `cache_control` through the hook of pydantic-ai for user prompt items.
- Each other model gets the request as one text, as before.

## Capabilities

- Modified: `roadmap-stage/returns`.

## Impact

- Spend: in a run of #5041 on 2026-11-30, 8 returns wrote about 52,300 tokens each, about 1.07 USD of 1.97 USD.
- The fix-plan step uses the same planner, so it gets the same break.
- The review runs keep their request as one text.

## Feasibility

A live test on `claude-sonnet-5-5` on 2026-11-30 sent two requests that differ only after the break. The first wrote 26,894 tokens to the cache. The second read 26,895 of 26,932 input tokens from the cache and wrote none.

## Existing Tool Considered

pydantic-ai has `CachePoint` and the hook `_map_user_prompt_content_item` for subclasses. Its OpenAI chat model maps `CachePoint` only to the field of OpenAI, and its OpenRouter model sends fields of OpenRouter. The subclass is a few lines on that hook.
