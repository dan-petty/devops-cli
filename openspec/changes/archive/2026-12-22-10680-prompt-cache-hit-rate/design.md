# Design

## Decisions
- Emit `type="cache_write"` on the existing `devops_cli_ai_tokens_total` counter with existing `row` label rather than creating a duplicate counter.
- Compute cache-read share as `cache_read_tokens / prompt_tokens` (`0.0%` when `prompt_tokens == 0`), matching the ledger definition where cache-read tokens are counted inside `prompt_tokens`.

## Rejected alternatives
- Add new `devops_cli_ai_cache_read_tokens_total` / `cache_write_tokens_total` counters: duplicates existing `devops_cli_ai_tokens_total`.
- Add a `task` label: duplicates the existing `row` label.
