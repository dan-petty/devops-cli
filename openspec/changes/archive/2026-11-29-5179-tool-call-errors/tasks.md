# Tasks: #5179 — Count tool call errors by class for each workflow

## 1. Core types, counter labels, and attempt context
- [x] Add `ToolOutcome.REFUSED`, `ToolErrorClass` (8 closed values), and `error_class` on `ToolCallRecord` / `error_answer` in `src/devops_cli/roadmap/agent_run.py`.
- [x] Add `emit_tool_call` and emit `error_class` from `start_run` and `end_run` in `src/devops_cli/roadmap/tool_metrics.py`; update `ROADMAP_TOOL_CALLS_TOTAL` help text in `src/devops_cli/telemetry/instruments.py`.
- [x] Add usage-error sequence signal in `src/devops_cli/telemetry/usage_errors.py`.
- [x] Add `tool_calls`, `tool_errors`, `tool_error_top`, and `tool_error_class` to `AttemptContext` and `record_attempt_tool` in `src/devops_cli/roadmap/job_result.py`.

## 2. Workflow dispatchers and tool error classification
- [x] Classify invalid arguments via `Hooks(tool_validate_error=...)` and wire `row` / `toolset` counter emission in `src/devops_cli/roadmap/refine/refine_investigation.py`, `refine.py`, `alternatives.py`, `stage_toolbox.py`, `stage.py`, `fix_plan.py`, `stage_agent.py`, `stage_tools.py`, `page_fetch.py`, `stage_github.py`, `ask_tools.py`, `item_comments.py`, and `mcp.py`.
- [x] Emit `devops_cli_roadmap_tool_calls_total` from `ToolCallLog` in `src/devops_cli/roadmap/implement/implement_tool_log.py` with `exit <N>` preserved on `Tool call:` log lines, handle `output_cap` in `implement_step.py`, pass `row` for `implement` vs `fix_checks`, and propagate runner stats through `StepOutcome`, `ImplementRecordKey`, `implement_report.py`, and `implement_submit.py`.

## 3. Grade report and Prometheus alerts
- [x] Add `TOOL_CALLS` and `TOOL_ERRORS` LogQL queries, `ToolErrorRate` models, and rendering to `src/devops_cli/roadmap/job_grade_report.py` and `src/devops_cli/lang/en/messages.py`.
- [x] Add `RoadmapToolErrorsRise` alert rule to `k8s/devops/monitoring/prometheus-rules-values.yaml` and `promtool test rules` cases to `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`.
- [x] Update `docs/TELEMETRY.md`, `docs/CLUSTER.md`, `docs/roadmap/job-success.md`, and regenerate docs (`uv run devops docs generate`).
- [x] Add failing-first tests covering all acceptance criteria and run full relevant suites and CI checks.
