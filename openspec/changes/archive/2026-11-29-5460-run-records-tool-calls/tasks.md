# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for run-indexed `ToolCallRecord`/`RunTrace`, run-grouped stage comments, per-run result-line counts (`fix-plan`, `refine`, `alternatives`), `step start`, path classes with per-run HMAC digests, closed `limit_class`, `cache_read` counter, and `first_request_input_tokens`
  - Verification: `$ .venv/bin/pytest -q tests/ai/client/test_roadmap_agent_run.py tests/roadmap/stage/test_roadmap_stage_trace_runs.py tests/roadmap/implement/test_roadmap_implement_limits.py tests/roadmap/implement/test_roadmap_implement_step_trace.py tests/ai/spend/test_ai_spend_ledger_cache_tokens.py tests/roadmap/test_job_result.py`
- [x] 1.2 Implement `ToolCallRecord` (`run_index`, `row`), `RunTrace` (`first_request_input_tokens`, `combined`, `tool_counts_by_run`), and grouped `_run_report` stage comments
  - Verification: `$ .venv/bin/pytest -q tests/ai/client/test_roadmap_agent_run.py tests/roadmap/stage/`
- [x] 1.3 Emit run-indexed tool-call counts in `log_job_result` for `fix-plan`, `refine`, and `alternatives` with no tool arguments and no `fix-plan` PR comment
  - Verification: `$ .venv/bin/pytest -q tests/roadmap/test_job_result.py tests/roadmap/steps/test_roadmap_fix_plan.py tests/roadmap/refine/ tests/roadmap/test_alternatives*.py`
- [x] 1.4 Implement `step start`, path class + per-run HMAC digest logging, closed `LimitClass` mapping and `limit_reached` logging, and `StepOutcome.first_request_input_tokens`
  - Verification: `$ .venv/bin/pytest -q tests/roadmap/implement/`
- [x] 1.5 Emit `devops_cli_ai_tokens_total{type="cache_read"}` with row label in `SpendLedger.record_request`
  - Verification: `$ .venv/bin/pytest -q tests/ai/spend/test_ai_spend_ledger.py tests/ai/spend/test_ai_spend_ledger_cache_tokens.py tests/ai/spend/test_ai_spend_prometheus.py`

## 2. Documents

- [x] 2.1 Verify code quality, types, docs, and OpenSpec checks
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs,openspec,test-tree`
