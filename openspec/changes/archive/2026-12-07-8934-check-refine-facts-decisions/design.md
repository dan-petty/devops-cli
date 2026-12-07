# Design

## Decisions
- Reuse `_inline_code_spans` and `_missing_path_for_span` in `src/devops_cli/docs/path_collector.py` (`missing_paths_in_text`, `missing_paths_in_entries`) so refine applies the same path-existence rules as `devops docs check`, while skipping spans followed by `*(target)*` or `*(example)*`.
- Run `_unknown_path_errors` and `_cannot_build_path_failure` deterministically before calling `refine_judge` so missing cited paths fail fast as `unknown_path` without an LLM call.
- Pass read-only `InvestigationTools` (`search_code`, `read_file`) via `build_agent` inside `refine_judge.judge` only when `isinstance(client, Model)` and keep `verify(client, given)` as the fallback for plain `.chat_structured` test doubles.
- Pass `adr_index` into `refine_judge.judge` (loading from `docs/adr/` when omitted) and inject refine-specific decision, ADR, and `cannot_build` rules in `_REFINE_REVIEW_EXTRA_RULES` rather than altering `roadmap_stage_verify.md`.
- Record a `cannot_build` judge refusal as a `record_only` `JobFailure` (`refine.judge = refused`, `refine.judge_findings`, no issue comment, no `CANNOT_BUILD` label) so a later round retries with the findings.

## Rejected alternatives
- Reimplementing a separate path parser or separate LLM reviewer loop outside `path_collector.py` and `stage_verify.verify`: rejected to avoid duplicate rules and keep `verify` open-finding filtering consistent.
- Modifying `roadmap_stage_verify.md` directly: rejected because stage plan verification shares that prompt and must not receive refine-only `cannot_build` instructions.
