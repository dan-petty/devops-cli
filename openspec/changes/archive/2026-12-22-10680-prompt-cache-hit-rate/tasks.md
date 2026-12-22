# Tasks

## 1. Behavior

- [x] 1.1 Emit `type="cache_write"` on `devops_cli_ai_tokens_total` and add `Cache-Read Share` to `devops ai cost report --by model`
  - Verification: `$ uv run pytest tests/ai/spend/test_ai_spend_ledger_cache_tokens.py -q`

## 2. Documents

- [x] 2.1 Validate OpenSpec archive
  - Verification: `$ uv run devops openspec archive 10680-prompt-cache-hit-rate`
