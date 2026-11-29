## ADDED Requirements

### Requirement: Cache-read counter series
The `devops_cli_ai_tokens_total` metric SHALL emit a `type="cache_read"` series from `cache_read_tokens` with the request's `row` label without modifying ledger columns.

#### Scenario: Request with cache-read input
- **WHEN** `SpendLedger.record_request` runs with `cache_read_tokens=40` for row `stage`
- **THEN** `devops_cli_ai_tokens_total` emits `40` with `type="cache_read"` and `row="stage"`, and the SQLite ledger columns stay unchanged

### Requirement: Job result line carries per-run tool counts
`log_job_result` SHALL serialize non-empty per-run tool call counts (`tool_calls={...}`) keyed by run index and tool name without tool arguments.

#### Scenario: Job result line with per-run tool counts
- **WHEN** `fix-plan`, `refine`, or `alternatives` logs a result line with tool counts across multiple runs
- **THEN** the logged result line holds compact JSON counts keyed by run index and tool name and no tool arguments
