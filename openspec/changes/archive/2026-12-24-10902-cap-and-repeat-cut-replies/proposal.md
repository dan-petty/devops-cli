# Proposal: #10902

## Why
A DeepSeek reply can run to the output token limit of 131,072 tokens and hold no answer. The job then fails with `output_cap`. On 2026-12-24, 5 refine jobs and 1 review job of a plan pull request failed for this cause.

## What Changes
- The tasks `refine`, `refine_review`, `consolidate`, `review` and `review_defects` cap a reply at 64,000 tokens.
- When the limit cuts a structured reply, `run_structured_output` starts the run once more with the same messages.

## Capabilities
- `deepseek-reasoning-budget`: the structured DeepSeek tasks have an output cap.
- `roadmap-failure-taxonomy`: a cut structured reply is asked for again before the job fails.

## Impact
A reply that has no end stops at about half its present cost. A job fails only when 2 replies in sequence have no end. Each structured call of the CLI gets the second run, with all models.

## Feasibility
The messages of 3 failed refine items (#9695, #11060, #11066) went to the model again, with reasoning on and a cap of 48,000 tokens. In the last series, 5 of 36 replies ran to the cap and 31 gave an answer, so the fault is random. With that rate, 2 replies in sequence have no end in about 2% of the calls. A good reply needs a large cap: in 5 days the largest had 63,706 tokens.

## Existing Tool Considered
pydantic-ai has output retries, but it raises `OutputTokenLimitExceeded` and sends no retry for a cut reply. The gateway can repeat a failed request, but a cut reply is a request that succeeded.
