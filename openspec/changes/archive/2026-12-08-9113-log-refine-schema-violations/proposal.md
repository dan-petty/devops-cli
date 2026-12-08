# Proposal: #9113

## Why
Refine fails on many items with the class `parser`, and its warning gives only the count of schema violations. On 2026-12-08, `devops roadmap explain` reports this class for 10 open items, and the Service log of v0.320.2 holds lines such as `Refine skipped #7358 in dan-petty/devops-cli: its model call failed (StructuredOutputValidationError, LLM_INFERENCE_ERROR, 1 schema violation(s)).` No line names the field of the reply that failed, so an agent cannot find the cause.

## What Changes
- The warning of a refine model call that failed the schema adds the path, the type and the message of the first violations, as the stage job does (#4269).
- `violation_summary` moves from `src/devops_cli/roadmap/stage/stage.py` to `src/devops_cli/roadmap/failure.py`, with the new helper `first_violations`, so stage and refine write one text.

## Capabilities
- `roadmap-refine/writes`: a new requirement "The warning of a reply that failed the schema names its first violations".

## Impact
The Service log of refine names the failed schema field. The error that ends the round, the job record and the issue comments do not change.

## Feasibility
`StructuredOutputValidationError.violation_texts` (`src/devops_cli/ai/client/structured.py:191`) already holds masked and cut texts for each failed call. The stage job logs them through `violation_summary`. Refine dropped them in `_failed_item` (`src/devops_cli/roadmap/refine/refine.py`).

## Existing Tool Considered
None applies: the text exists in the error object, and the change reuses the formatter of the stage job. Cost: about 60,000 tokens and 30 minutes.
