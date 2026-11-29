# roadmap-stage Specification

## Purpose

Track per-run tool call attribution (`run_index`, `row`), grouped stage comments, per-run job result tool counts, and first-request input token counts across stage, fix-plan, refine, and alternatives runs.

## Requirements

### Requirement: Run index and row on tool calls
Each `ToolCallRecord` SHALL store `run_index` (default `1`) and `row` (default `"plan"`), and `RunTrace.combined` and `ToolboxClient` SHALL assign sequential run indices and preserve each run's `row`.

#### Scenario: Plan retry followed by review run
- **WHEN** a stage item runs an initial plan pass, retries after a gate return, and runs a review pass
- **THEN** tool records carry `run_index` `1`, `2`, and `3` and rows `"plan"`, `"plan"`, and `"review"`

### Requirement: Stage comment groups by run
`_run_report` SHALL render one labeled group per `run_index` naming the run's `row`, listing each call only under its run.

#### Scenario: Stage comment across two runs
- **WHEN** a stage trace has calls in run `1` (`plan`) and run `2` (`review`)
- **THEN** the rendered stage comment contains distinct grouped blocks for run `1` (`plan`) and run `2` (`review`)

### Requirement: Fix-plan, refine, and alternatives result counts
`fix-plan`, `refine`, and `alternatives` SHALL report tool call counts keyed by run index and tool name on their `log_job_result` result line with no tool arguments, and `fix-plan` SHALL post no PR comment for these counts.

#### Scenario: Two-run fix-plan, refine, and alternatives results
- **WHEN** `fix-plan`, `refine`, or `alternatives` records tool calls across two runs
- **THEN** its result line includes per-run counts keyed by run index and tool name and zero tool arguments

### Requirement: First request input count on agent traces
`RunTrace` SHALL record `first_request_input_tokens` once from the first response as `input_tokens + cache_read_tokens + cache_write_tokens`.

#### Scenario: First response with cache tokens
- **WHEN** the first reply reports `input_tokens=100`, `cache_read_tokens=40`, and `cache_write_tokens=10` and a second reply follows
- **THEN** `first_request_input_tokens` equals `150` and is unchanged by later replies
