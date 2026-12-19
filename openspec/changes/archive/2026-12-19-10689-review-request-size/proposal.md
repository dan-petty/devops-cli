# Proposal: #10689

## Why
The result line of the job `review` holds no request size, model or route. `devops roadmap eval grades --by-model` gives no row for it, so a model change of `review` cannot use the p90 request.

## What Changes
- `run_review` runs inside an attempt context. The ledger records the model call of the verdict there, so the result line holds `input_tokens_max`, `model` and `route` when the call recorded them.
- The part of #10689 that adds `devops roadmap eval review` and the person verdict labels is #10751.

## Capabilities
- `review-result-line-usage` (new).

## Impact
The result line of `review` only. A verdict by rule has no model call and no new field.

## Feasibility
Other model jobs get these fields from the attempt context (#5176).

## Existing Tool Considered
The attempt context of `job_result.py`. No new tool.
