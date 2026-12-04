## MODIFIED Requirements

### Requirement: Job result line carries per-run tool counts
`log_job_result` SHALL serialize non-empty per-run tool call counts (`tool_calls={...}`) keyed by run index and tool name without tool arguments.

#### Scenario: Job result line with per-run tool counts
- **WHEN** `fix-checks`, `refine`, or `alternatives` logs a result line with tool counts across multiple runs
- **THEN** the logged result line holds compact JSON counts keyed by run index and tool name and no tool arguments
