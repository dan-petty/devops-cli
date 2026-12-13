# Proposal: #9645

## Why
The result lines of the jobs `stage` and `implement` carry no cost figure, and the lines of `stage` carry no model (#9645). The count of 2026-12-12 and 2026-12-13 (957 result lines, 466.75M tokens) found 31 `stage` lines with no `model` and no `cost_usd_micros`, and 15 `implement` lines with `model` on 14 and `cost_usd_micros` on none. The two jobs hold 309M tokens, 66% of the total. The grades and the cost report (`cost_usd_micros_per_success` in `src/devops_cli/roadmap/job_funnel.py`) cannot rank the largest cost, or compare the models of the two jobs.

## What Changes
- `ToolStats` (`src/devops_cli/roadmap/phases/agent.py`) gets `cost_usd_micros`. `run_agent` opens an attempt context around the agent run, and the spend ledger adds the cost of each request to it (`record_run_spend` calls `track_request_spend`, which calls `record_attempt_ai`). `with_model_stats` writes the tally in the report when the ledger counted a request.
- `_TOOL_INT_FIELDS` in `src/devops_cli/roadmap/implement/implement_submit.py` reads `cost_usd_micros` from the tool marks, so the implement line holds it next to `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route`.
- `StageOutcome` (`src/devops_cli/roadmap/stage/stage_job_phases.py`) gets `cost_usd_micros`, `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route`. `run_stage_agent` opens an attempt context around the agent run (the spend hook of the stage agent writes to it) and copies the tally to the outcome.
- `StageAttempt` (`src/devops_cli/roadmap/stage/stage.py`) holds the same fields. `counts()` adds the numbers and a new `names()` gives `model` and `route` to `log_job_result`.
- `docs/roadmap/job-success.md` (generated from `JOB_RESULTS` in `src/devops_cli/roadmap/job_result.py`) names the new fields of the two jobs.
- A run with no counted model request (a kilo run, a setup end, a Job that ended with no result) gives no field. The line stays as it is, with no invented 0.

The change fits one pull request.

## Capabilities
- `roadmap-service-logs`: ADDED requirement "The stage and implement lines hold the model and cost of the agent run".

## Impact
- The `stage` and `implement` result lines gain `cost_usd_micros`, and the `stage` line gains `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route`. The Loki rules and the dashboards that parse the line read each field with its own regular expression, so a longer line parses as before. The per-model grades, the cost sums and `cost_usd_micros_per_success` now count the two jobs.
- The agent containers run no extra model request. The tally reuses the spend records that they already write.

## Feasibility
- `git grep -n "cost_usd_micros" -- src` shows that the line writer `log_job_result` takes `cost_usd_micros` from `AttemptContext.counts()` (`src/devops_cli/roadmap/job_result.py`) and that the refine and refine_judge rows run inside `attempt_context()`.
- The stage agent has `spend_capability("agent_run", "stage")` (`src/devops_cli/roadmap/stage/stage_agent.py`), and `_Conversation.turn` of the implement agent calls `record_run_spend`. Both end in `record_attempt_ai`, which tallies only when an attempt context is open. Neither agent container opened one, so the cost was lost.
- Implement already writes `model`, `models` and the input token counts through `ToolStats` and the record mark `implement.tools`. Only the cost is missing there. The stage outcome (`out/outcome.json`) holds token sums and no model, so `stage` lacks all the fields.

## Existing Tool Considered
The attempt context and the spend ledger of the repository cover the need. The change adds no tool and no ledger. Build cost: about 60 lines of source, 6 tests and 1 generated document, under 100k tokens. The change deletes no internal code.
