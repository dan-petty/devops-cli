# Design

## Decisions

1. **Tool call attribution (`ToolCallRecord`, `RunTrace`)**: Default `run_index: int = 1` and `row: str = "plan"` preserve backward compatibility for existing test constructors and persisted records. `ToolboxClient.chat_structured` passes `run_index=len(self.traces) + 1`, and `RunTrace.combined` assigns sequential indices when combining plain traces whose `run_index` defaults to `1`.
2. **Stage comment grouping**: `_run_report` groups `trace.tool_calls` by `run_index` in order, labeling each block with `Run {run_index} ({row}):`, keeping calls strictly separated per run.
3. **Result-line counts (`log_job_result`)**: Serialize sanitized `{run_index: {tool_name: count}}` as compact JSON (`tool_calls={...}`) inside `log_job_result` only when non-empty, leaving existing lines without tool counts unchanged so existing parsers and snapshot assertions stay intact and no tool arguments leak.
4. **Closed path classification and per-run HMAC digest**: Classify paths in a single closed helper (`tests/` -> `test file`, `AGENTS.md`/`CONTEXT.md`/`docs/guidelines/` -> `rule document`, `openspec/changes/` -> `change folder`, other file with extension -> `named file`, else `other`) and hash with `hmac.new(run_key, path.encode(), sha256).hexdigest()[:16]` using a per-run `secrets.token_bytes(32)` key stored only in memory on `ToolCallLog`.
5. **Closed limit class mapping (`implement_limits.py`)**: Map stop causes to `LimitClass` (`refusals`, `turns`, `input`, `time`) with a closed mapping next to `StepBudget` and raise `ValueError` on unknown limit reasons. Emit `limit_reached limit_class=<class>` cleanly without prompt/tool content while preserving existing `UsageLimitExceeded:` / `LimitReached:` exception text compatibility.
6. **`cache_read` counter & first request input tokens**: Emit `AI_TOKENS_TOTAL` with `type="cache_read"` alongside existing token types when `cache_read_tokens > 0` without modifying SQLite ledger columns. Compute `first_request_input_tokens` once from the first `ModelResponse` usage as `input_tokens + cache_read_tokens + cache_write_tokens` on both `RunTrace` and `StepOutcome` (preserving `first_request_tokens` for existing callers).

## Rejected alternatives

- Deriving run indices from log timestamps or adding a fifth `"other"` limit class (brittle / hides unmapped stop reasons).
- Posting tool counts in PR comments for `fix-plan` (PRs can merge immediately; Loki result lines persist).
- Plain SHA-256 digests for read paths (vulnerable to dictionary reversal on public repository paths).
