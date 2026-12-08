# Tasks

## 1. Red tests

- [x] 1.1 Write failing tests in `tests/ai/personas/test_chat_eval.py` covering corpus validation (`--check-corpus` and missing `expected_facts`), dual-arm `pydantic_evals` deterministic scoring (1 call per item/arm, no model judge), `chat_prompt_digest` isolation (`role.md` vs `review_group_analysis.md`), strict threshold verdicts (`== threshold` vs `> threshold`), `RunRecord` rows (`arm`, `lens`, `rule_id`, `chat_prompt_digest`, `passed`), and preserved `architect` default on `devops ai chat`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/personas/test_chat_eval.py -q`

## 2. Implementation

- [x] 2.1 Add `Mechanism.CHAT_EVAL`, `chat_prompt_digest` / `generic_chat_prompt`, packaged `chat_eval_corpus.json`, `chat_eval.py`, `plan_ai_chat_eval`, and `devops ai chat-eval` CLI command
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest tests/ai/personas/test_chat_eval.py tests/ai/test_run_store.py tests/commands/test_ai_cmd.py tests/commands/test_ai_model_gateway_dry_run.py tests/commands/test_cli_format_adoption.py -q`

## 3. Documents and OpenSpec

- [x] 3.1 Regenerate CLI documentation (`devops docs generate`) and verify `devops docs check` and `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs generate && UV_COMPILE_BYTECODE=0 uv run devops docs check && UV_COMPILE_BYTECODE=0 make lint`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
