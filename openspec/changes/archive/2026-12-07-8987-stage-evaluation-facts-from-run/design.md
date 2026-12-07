# Design

## Decisions

- Build `RunFacts` in `run_stage_agent` only when workspace setup finishes and `StageEngine.CODER` captures model messages (`RunTrace.absorb` over `FILE_TOOL_NAMES | SHELL_TOOL_NAMES`). Store the digest on `StageOutcome.facts`.
- Forward `outcome.facts` through `StageAttempt.facts`, `check_in`, `deadline_end`, and `_maybe_evaluate_stage_failure` so `provider`, `spend_limit`, `ci_infra`, `setup`, `timeout`, and staged/failed finishes keep the same trace facts.
- Represent unavailable counts (`repeat_reads`, `repeat_searches`, `tool_errors`, `context_tokens`, `open_findings`) as `None` in `RunFacts` and serialize them as `unknown` on `roadmap job evaluation:` lines and `null` in JSON prompts.

## Rejected alternatives

- Re-parsing raw message JSON in `publish`: rejected because `messages` live only in the `agent` container (`stage_job_phases.run_stage_agent`).
- Keeping `0` defaults for missing counts: rejected because uninstrumented paths (`kilo`, pre-agent failures) and untracked fields (`open_findings` in stage) became indistinguishable from clean `0` runs.
