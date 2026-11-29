# Design: Log tokens on fix-checks result lines

## Decisions

1. **Pod-volume hand-off via `AgentOutcome.counts`**: `AgentOutcome` already defines `counts: dict[str, int]` on `outcome.json` inside the shared `run` volume between `agent` and `publish`. Storing `{"tokens": model.tokens}` avoids Valkey dependencies inside runner pods and preserves `tokens is None` for Tier 1 runs.
2. **`FixChecksReport` optional `tokens` field**: Keeping `tokens: int | None = None` omits `"tokens"` from `FixChecksReport.to_json()` whenever no model repair ran, preventing absent counts from being reported as `0`.
3. **Shared result-line parser in `fix_checks_row`**: `_result_entry` parses `(result, tokens)` once so `result_of` keeps returning `str | None` and `_report` passes `"tokens"` in `counts` to `log_job_result` only when present as a non-boolean integer.
