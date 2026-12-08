# Proposal: #5818

## Why

Issue #4830 added ordered persona lens selection (`select_lens`), bounded telemetry (`AI_LENS_TOTAL`), and `--persona auto` in `devops ai chat`, while keeping `architect` as the omitted default until an empirical chat measure shows that the selected persona lens outperforms the generic chat prompt (#5818). Without a deterministic fixed-corpus evaluation comparing the selected-lens arm against the generic-prompt arm, `select_lens` cannot be validated or promoted to the default safely.

## What Changes

- Add `Mechanism.CHAT_EVAL = "chat-eval"` in `src/devops_cli/ai/run_store.py` and implement deterministic fixed-corpus chat evaluation over `pydantic_evals` in `src/devops_cli/ai/personas/chat_eval.py`.
- Add the packaged JSON corpus manifest `src/devops_cli/ai/personas/chat_eval_corpus.json` holding threshold and corpus items grounded in checked repository documents (`CONTEXT.md`, `docs/CLI_REFERENCE.md`, `SECURITY.md`, `docs/TESTING.md`, `ARCHITECTURE.md`, `k8s/README.md`).
- Expose `chat_prompt_digest` and generic `chat.md` prompt loading in `src/devops_cli/ai/personas/__init__.py` and reuse it in both `devops ai chat` and `devops ai chat-eval`.
- Add `devops ai chat-eval` (`--corpus`, `--check-corpus`, `--model`, `--format`, `--json`, `--dry-run`) in `src/devops_cli/commands/ai.py` and request plan helper `plan_ai_chat_eval` in `src/devops_cli/ai/ai_plans.py`, while keeping `architect` as the default `--persona` of `devops ai chat`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-chat-personas`: Add `devops ai chat-eval` with packaged JSON corpus manifest, `chat_prompt_digest` reuse across `chat` and `chat-eval`, deterministic `pydantic_evals` fact-matching evaluation without a model judge, run-store recording, threshold comparison, and preserved `architect` default on `devops ai chat`.

## Impact

- Fits in one pull request.
- Adds `src/devops_cli/ai/personas/chat_eval.py`, `src/devops_cli/ai/personas/chat_eval_corpus.json`, and tests under `tests/ai/personas/test_chat_eval.py`.
- Modifies `src/devops_cli/ai/personas/__init__.py`, `src/devops_cli/ai/run_store.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/config/help.py` (or help strings), and command contract tests (`tests/commands/test_ai_model_gateway_dry_run.py`, `tests/commands/test_cli_format_adoption.py`), plus regenerated docs (`docs/CLI_REFERENCE.md`).

## Feasibility

Confirmed in repository files:

- `pydantic_evals` is already locked in `uv.lock` and used by `src/devops_cli/ai/gateway_probes.py` and `src/devops_cli/ai/gateway_evaluators.py`.
- `src/devops_cli/ai/personas/lens.py` exports `LensEvidence` and `select_lens`; `src/devops_cli/commands/ai.py` computes `content_digest(persona_def.chat_prompt)` for `chat_prompt_digest`.
- Offline tests double the model edge cleanly with `ModelFake`.

## Existing Tool Considered

Uses the already-locked library `pydantic-evals` (`Dataset`, `Case`, `Evaluator`, `EvaluatorContext`, `EvaluationReason`) for fixed-dataset dual-arm evaluation and reporting, keeping only persona selection (`select_lens`), prompt digesting (`chat_prompt_digest`), corpus manifest loading, and threshold verdict formatting in project code.
