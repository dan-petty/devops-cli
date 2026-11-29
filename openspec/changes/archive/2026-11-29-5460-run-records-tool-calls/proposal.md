# Proposal: #5460

## Why

Run records and counters do not split tool calls or tokens by run, step, or path class:
- `RunTrace.combined` flattens planner and review runs without a run index or row label on each `ToolCallRecord`, and the stage comment renders a single flat list.
- `fix-plan`, `refine`, and `alternatives` do not emit tool-call counts per run index on their result lines.
- `implement` logs no `step start` marker per task group, logs no path class or keyed digest on `read_file`/`grep`/`list_files`/`edit_file` calls, and logs no limit class on `limit_reached` stops.
- `devops_cli_ai_tokens_total` emits `prompt`, `completion`, and `reasoning` but omits `cache_read` even though `SpendLedger.record_request` already receives `cache_read_tokens`.
- Agent runs do not record `first_request_input_tokens` across `input_tokens + cache_read_tokens + cache_write_tokens`.

## What Changes

1. Add `run_index: int = 1` and `row: str = "plan"` to `ToolCallRecord`, `run_index: int = 1` and `first_request_input_tokens: int = 0` to `RunTrace`, assign sequential `run_index` in `ToolboxClient.chat_structured` / `RunTrace.combined`, and expose `tool_counts_by_run(...)` on `RunTrace`.
2. Group `_run_report` in `src/devops_cli/roadmap/stage/stage.py` by `run_index`, naming each group's `row` and numbering calls within each run.
3. Attach per-run `RunTrace` tool counts (no tool arguments) to `log_job_result` for `fix-plan`, `refine`, and `alternatives`, without posting any PR comment in `fix-plan`.
4. Emit `step start group=<n>` at the start of each implement step, emit path class (`named file`, `test file`, `rule document`, `change folder`, `other`) plus 16-hex HMAC-SHA256 keyed digest (fresh 32-byte `secrets.token_bytes(32)` per run, never logged) for `read_file`/`grep`/`list_files`/`edit_file` in `implement_tool_log.py`, and add closed `LimitClass` (`refusals`, `turns`, `input`, `time`) mapping in `implement_limits.py` logged on `limit_reached` stops.
5. Emit `AI_TOKENS_TOTAL` with `type="cache_read"` and the request's `row` when `cache_read_tokens > 0` in `src/devops_cli/ai/spend/ledger.py` without changing ledger SQLite columns.
6. Record `first_request_input_tokens` (`input_tokens + cache_read_tokens + cache_write_tokens` of the first reply only) on `RunTrace` and `StepOutcome` / `_step_spend`.

## Capabilities

### Modified Capabilities

- `command-telemetry`: Add `type="cache_read"` emission on `devops_cli_ai_tokens_total` and per-run `tool_calls` count payloads in `log_job_result`.
- `roadmap-stage`: Add `run_index`, `row`, and `first_request_input_tokens` on `ToolCallRecord`/`RunTrace`, run-grouped stage comments, and per-run result counts for `fix-plan`, `refine`, and `alternatives`.
- `roadmap-implement-step`: Add `step start group=<n>`, closed path classification and per-run HMAC digest on file-tool logs, closed `limit_class` mapping on `limit_reached`, and `first_request_input_tokens` on `StepOutcome`.

## Impact

- Code: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stage/stage_toolbox.py`, `src/devops_cli/roadmap/steps/fix_plan.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/refine/refine_investigation.py`, `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/implement/implement_limits.py`, `src/devops_cli/roadmap/implement/implement_tool_log.py`, `src/devops_cli/roadmap/implement/implement_step.py`, `src/devops_cli/roadmap/implement/implement_run.py`, `src/devops_cli/ai/spend/ledger.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/ai/client/test_roadmap_agent_run.py`, `tests/roadmap/stage/test_roadmap_stage_trace_runs.py`, `tests/roadmap/steps/test_roadmap_fix_plan.py`, `tests/roadmap/implement/test_roadmap_implement_limits.py`, `tests/roadmap/implement/test_roadmap_implement_step_trace.py`, `tests/ai/spend/test_ai_spend_ledger_cache_tokens.py`, `tests/roadmap/test_job_result.py`.

## Feasibility

Verified directly against all target modules, existing `RunTrace`, `StepBudget`, `SpendLedger.record_request`, `log_job_result`, and `RequestUsage` fields (`input_tokens`, `cache_read_tokens`, `cache_write_tokens`).

## Existing Tool Considered

None found (`verdict: none` in #5460); uses existing OpenTelemetry metrics, `pydantic_ai` usage fields, and standard-library `hmac` and `secrets`.
