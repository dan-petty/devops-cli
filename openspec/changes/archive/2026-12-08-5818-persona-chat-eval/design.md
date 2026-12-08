# Design

## Decisions

1. **Lazy `pydantic_evals` wrapper in `src/devops_cli/ai/personas/chat_eval.py`:**
   Import `pydantic_evals` (`Case`, `Dataset`, `Evaluator`, `EvaluatorContext`, `EvaluationReason`) inside evaluation helpers (matching `src/devops_cli/ai/gateway_probes.py` and `src/devops_cli/ai/gateway_evaluators.py`) so importing CLI modules stays fast (`CLI startup` threshold).
2. **Packaged JSON corpus manifest and strict item validation:**
   Store the default corpus in `src/devops_cli/ai/personas/chat_eval_corpus.json` with `threshold` (`float` in `[0.0, 1.0]`) and `items` (each holding non-empty `id`, `prompt`, `expected_facts: list[str]` with at least one non-empty string, plus optional `paths`, `labels`, `findings`, `step_role` for `LensEvidence`). Loading raises `ValidationError` naming the item id/index and missing field when any required field is absent or empty.
3. **Shared `chat_prompt_digest` and isolated prompt arms:**
   Export `generic_chat_prompt(tasks_dir=...)` and `chat_prompt_digest(prompt_text)` in `src/devops_cli/ai/personas/__init__.py` (`digest(prompt_text)`).
   - Generic arm uses `chat.md` alone (`arm="generic"`, `lens="none"`, `rule_id=""`).
   - Selected-lens arm resolves `select_lens(item.to_evidence())` and uses `PERSONAS[choice.lens].chat_prompt` when matched (`arm="lens"`, `lens=choice.lens.value`, `rule_id=choice.rule_id`), or generic `chat.md` (`lens="none"`, `rule_id=""`) when unmatched.
   Editing `architect/role.md` changes the lens-arm digest, while editing `src/devops_cli/ai/tasks/review_group_analysis.md` affects neither digest.
4. **Deterministic fact scoring and threshold verdict (`> threshold`):**
   Each call runs one model completion (`client.chat(system, item.prompt, use_cache=False)` -> 1 model call per `(item, arm)`). A deterministic `FactMatchEvaluator` passes only when every non-empty `expected_fact` appears case-insensitively in the response text. Selection improves the result strictly when `lens_pass_rate - generic_pass_rate > manifest.threshold` (equal to threshold returns `improves=False`).
5. **Run store integration and default preservation:**
   Record each non-check evaluation run with `Mechanism.CHAT_EVAL` (`RunRecord.setup` holds model, sampling, threshold, selector rules digest; `RunRecord.subject` holds `corpus_digest` and item count; `RunRecord.results` holds `threshold`, `lens_pass_rate`, `generic_pass_rate`, `difference`, `improves`, and per-call `rows`). Keep `architect` as the default `--persona` on `devops ai chat`.

## Rejected alternatives

- **LLM judge or embedding similarity:** Rejected because ADR 0005 (`docs/adr/0005-review-findings-come-from-tools-not-models.md`) notes non-determinism across judge runs and added model cost/variance, and corpus items carry ground-truth facts from checked repository documents.
- **Mode flag on `devops ai chat` or reuse of `CorpusScore`:** Rejected because `CorpusScore` tracks review defects (`review_prompt_digest`, `src/devops_cli/ai/review/defects.py`) without persona chat prompts (`role.md` + `tasks/chat.md`), and batch evaluations belong in their own command + `RunRecord` (`Mechanism.CHAT_EVAL`).
- **Comparing `select_lens` against `architect` default instead of generic `chat.md`:** Rejected because the goal is to isolate the contribution of the selected persona role over no persona role (`architect` is one persona lens).
