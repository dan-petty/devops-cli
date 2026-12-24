# Proposal: #10902

## Why
A DeepSeek reply can run to the output token limit of 131,072 tokens and hold no answer. The job then fails. On 2026-12-24, 5 refine jobs and 2 reviews of a plan pull request failed for this cause. In the 7 days before, it also stopped the refine judge at least 12 times.

## What Changes
- The tasks `refine`, `refine_review`, `consolidate`, `review` and `review_defects` of the Service cap a reply at 64,000 tokens.
- When the limit cuts a reply, `run_structured_output` and `investigate` send the request one more time.
- The refine judge gives the class `output_cap` for a cut reply, not `provider`.
- The spend ledger holds a record for each attempt.

## Capabilities
- `deepseek-reasoning-budget`: the refine, consolidate and review tasks have an output cap.
- `roadmap-failure-taxonomy`: a cut reply is asked for again before the job fails.

## Impact
A reply that has no end stops at about half its present cost. A job fails only when 2 replies in sequence have no end. The second attempt applies to each model. The cap applies only to the Service, so `ai.max_tokens` of a user stays in force.

## Feasibility
The messages of 3 failed refine items (#9695, #11060, #11066) went to the model again, with reasoning on and a cap of 48,000 tokens. In the last series, 5 of 36 replies ran to the cap and 31 gave an answer, so the fault is random. With that rate, 2 replies in sequence have no end in about 2% of the calls. From 2026-12-17 to 2026-12-21, 99% of the good replies had fewer than 65,536 tokens, and the largest had about 84,800. The cap cuts the few larger replies, and the second attempt can answer them.

## Existing Tool Considered
pydantic-ai has the capability `RetryOnModelErrors`, but it does not fit: `design.md` gives the causes. This change uses the signal `RetryModelRequest` of the same library. The gateway can repeat a failed request, but a cut reply is a request that succeeded.
